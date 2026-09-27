"""Contract tests for License Validation Protocol v1 (see docs/protocol.md).

These pin the wire contract between the MT4 EA (apps/ea-mt4) and this API: the
X-Signature transport, the Protocol v1 status vocabulary, response-signature
integrity, and nonce anti-replay.
"""

import time
import uuid
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core.protocol import (
    SIGNATURE_HEADER,
    STATUS_EXPIRED,
    STATUS_REVOKED,
    STATUS_SUSPENDED,
    STATUS_VALID,
    STATUS_VERSION_TOO_OLD,
    to_wire_status,
)
from app.core.security import compute_hmac_sha256, sign_response
from app.models.models import Account, Client, License, Release
from app.services import nonce_store

SERVER = "ValburyAsia-Live"
COMPANY = "Valbury Asia Futures"
def license_key_for(account: int) -> str:
    """Unique key per account: `licenses.key` carries a UNIQUE constraint."""
    return f"sk_live_ct{account:09d}"

# The EA identifies itself with a real build version, not "0.0.0".
EA_VERSION = "3.10"


def new_nonce() -> str:
    """Unique, protocol-valid nonce (>= 12 chars) per request."""
    return uuid.uuid4().hex


# Protocol v2: the terminal id is part of the signed message, so the helper below
# builds the string literally rather than calling build_request_message(). If the
# server-side builder ever drifts, these tests fail instead of agreeing with it.
# The independent cross-check against the MQL port lives in test_protocol_vectors.
TERMINAL_ID = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"


def build_body_and_headers(
    key: str,
    account: int,
    nonce: str,
    timestamp: int,
    ea_version: str = EA_VERSION,
    terminal_id: str = TERMINAL_ID,
) -> tuple[dict, dict]:
    """Reproduce exactly what the MQL4 EA sends.

    `account` is a bare JSON number, matching AccountInfoInteger() output.
    """
    message = f"{account}|{timestamp}|{nonce}|{SERVER}|{COMPANY}|{ea_version}|{terminal_id}"
    body = {
        "account": account,
        "timestamp": timestamp,
        "nonce": nonce,
        "server": SERVER,
        "company": COMPANY,
        "ea_version": ea_version,
        "terminal_id": terminal_id,
    }
    return body, {SIGNATURE_HEADER: compute_hmac_sha256(key, message)}


async def seed_licensed_account(
    db,
    account: int,
    *,
    key: str | None = None,
    status: str = "active",
    valid_days: int = 30,
) -> License:
    key = key or license_key_for(account)
    client = Client(name=f"Contract Test {account}", contact="ct@example.com")
    db.add(client)
    await db.flush()

    acc = Account(
        account_number=str(account),
        broker_server=SERVER,
        account_type="real",
        client_id=client.id,
    )
    db.add(acc)
    await db.flush()

    now = datetime.utcnow()
    lic = License(
        account_id=acc.id,
        key=key,
        status=status,
        duration_type="monthly",
        duration_value=1,
        starts_at=now,
        expires_at=now + timedelta(days=valid_days),
    )
    db.add(lic)
    await db.commit()
    return lic


@pytest.fixture(autouse=True)
def _clear_nonce_store():
    """Anti-replay state is process-global; isolate each test from the last."""
    nonce_store.reset()
    yield
    nonce_store.reset()


# ---------------------------------------------------------------------------
# Pure mapping: internal DB vocabulary -> Protocol v1 wire vocabulary
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("internal", "expected"),
    [
        ("active", STATUS_VALID),
        ("expired", STATUS_EXPIRED),
        ("suspended", STATUS_SUSPENDED),
        ("revoked", STATUS_REVOKED),
        ("rejected", STATUS_VERSION_TOO_OLD),
    ],
)
def test_to_wire_status(internal: str, expected: str):
    assert to_wire_status(internal) == expected


def test_to_wire_status_passes_through_unknown():
    # Never silently downgrade an unrecognised status to "valid".
    assert to_wire_status("some_future_status") == "some_future_status"


# ---------------------------------------------------------------------------
# Transport: signature carried in the X-Signature header (Protocol v1)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_validate_accepts_signature_in_header(client: AsyncClient, db_session):
    account = 900001
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))

    # Regression: the EA never puts `signature` in the body, so this must not 422.
    assert "signature" not in body

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == STATUS_VALID
    assert data["nonce"] == nonce


@pytest.mark.asyncio
async def test_validate_response_signature_is_verifiable(client: AsyncClient, db_session):
    """The EA recomputes this digest and rejects the reply when it differs."""
    account = 900002
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 200, resp.text
    data = resp.json()
    expected = sign_response(
        data["status"],
        data["expires_at"],
        data["grace_hours"],
        data["nonce"],
        data["server_time"],
        license_key_for(account),
    )
    assert data["signature"] == expected


@pytest.mark.asyncio
async def test_validate_accepts_signature_in_body_as_fallback(client: AsyncClient, db_session):
    account = 900003
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    timestamp = int(time.time())
    body, _ = build_body_and_headers(license_key_for(account), account, nonce, timestamp)
    body["account"] = str(account)  # the string form is equally acceptable
    body["signature"] = compute_hmac_sha256(
        license_key_for(account),
        f"{account}|{timestamp}|{nonce}|{SERVER}|{COMPANY}|{EA_VERSION}|{TERMINAL_ID}",
    )

    resp = await client.post("/v1/license/validate", json=body)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == STATUS_VALID


@pytest.mark.asyncio
async def test_validate_rejects_wrong_signature(client: AsyncClient, db_session):
    account = 900004
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    body, headers = build_body_and_headers(
        "sk_live_wrongkey_0000000000", account, nonce, int(time.time())
    )

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid signature"


@pytest.mark.asyncio
async def test_validate_rejects_missing_signature(client: AsyncClient, db_session):
    account = 900005
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    body, _ = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))

    resp = await client.post("/v1/license/validate", json=body)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid signature"


# ---------------------------------------------------------------------------
# Anti-replay (Protocol v1 rule 2)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_validate_rejects_replayed_nonce(client: AsyncClient, db_session):
    account = 900006
    await seed_licensed_account(db_session, account)
    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))

    first = await client.post("/v1/license/validate", json=body, headers=headers)
    assert first.status_code == 200, first.text

    # Byte-identical replay of an otherwise perfectly signed request.
    second = await client.post("/v1/license/validate", json=body, headers=headers)
    assert second.status_code == 401
    assert second.json()["detail"] == "Invalid nonce"


@pytest.mark.asyncio
async def test_validate_rejects_short_nonce(client: AsyncClient, db_session):
    account = 900007
    await seed_licensed_account(db_session, account)
    body, headers = build_body_and_headers(license_key_for(account), account, "tooshort", int(time.time()))

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid nonce"


# ---------------------------------------------------------------------------
# Status vocabulary surfaced to the EA
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("account", "license_status", "valid_days", "expected_wire"),
    [
        (900010, "suspended", 30, STATUS_SUSPENDED),
        (900011, "revoked", 30, STATUS_REVOKED),
        (900012, "active", -1, STATUS_EXPIRED),
    ],
)
async def test_validate_reports_wire_status(
    client: AsyncClient, db_session, account: int, license_status: str, valid_days: int, expected_wire: str
):
    await seed_licensed_account(db_session, account, status=license_status, valid_days=valid_days)
    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == expected_wire
    # Even a non-valid status must be signed, otherwise the EA cannot trust it.
    assert data["signature"] == sign_response(
        data["status"],
        data["expires_at"],
        data["grace_hours"],
        data["nonce"],
        data["server_time"],
        license_key_for(account),
    )


@pytest.mark.asyncio
async def test_validate_reports_version_too_old(client: AsyncClient, db_session):
    account = 900013
    await seed_licensed_account(db_session, account)
    release = Release(version="9.0.0", min_supported="9.0.0", sha256_hash="deadbeef", revoked=False)
    db_session.add(release)
    await db_session.commit()

    try:
        nonce = new_nonce()
        body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))
        resp = await client.post("/v1/license/validate", json=body, headers=headers)

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == STATUS_VERSION_TOO_OLD
        assert data["min_version"] == "9.0.0"
        assert data["signature"] == sign_response(
            data["status"],
            data["expires_at"],
            data["grace_hours"],
            data["nonce"],
            data["server_time"],
            license_key_for(account),
        )
    finally:
        await db_session.delete(release)
        await db_session.commit()


