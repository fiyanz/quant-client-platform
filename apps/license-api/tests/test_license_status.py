"""Tests for license status resolution and transactional integrity.

Covers the Fase 4 fixes: ``starts_at`` is honoured, an account holding several
licenses resolves to the usable one, naive-UTC timestamps convert correctly,
version comparison fails closed, and an audit entry is never written for a
rolled-back operation.
"""

import time
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.api.v1.license import compare_version
from app.core.clock import to_epoch, utcnow
from app.core.protocol import STATUS_VALID, to_wire_status
from app.core.security import create_admin_token, hash_password
from app.models.models import (
    Account,
    AdminUser,
    AuditLog,
    Client,
    License,
    LicenseStatus,
)
from app.services import license_service
from tests.test_license_validate import (
    SERVER,
    build_body_and_headers,
    license_key_for,
    new_nonce,
)


async def make_account(db_session, account_number: str) -> Account:
    client = Client(name=f"Acct {account_number}", contact=f"{account_number}@x.com")
    db_session.add(client)
    await db_session.flush()
    acc = Account(
        account_number=account_number,
        broker_server=SERVER,
        account_type="real",
        client_id=client.id,
    )
    db_session.add(acc)
    await db_session.flush()
    return acc


def make_license(
    account_id: int,
    key: str,
    *,
    status: str = "active",
    starts_in_days: float = -1,
    expires_in_days: float = 30,
    created_at=None,
) -> License:
    now = utcnow()
    return License(
        account_id=account_id,
        key=key,
        status=status,
        duration_type="monthly",
        duration_value=1,
        starts_at=now + timedelta(days=starts_in_days),
        expires_at=now + timedelta(days=expires_in_days),
        created_at=created_at or now,
    )


# ---------------------------------------------------------------------------
# starts_at is honoured
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_license_not_started_yet_is_not_active(db_session):
    acc = await make_account(db_session, "77000001")
    db_session.add(make_license(acc.id, license_key_for(77000001), starts_in_days=7))
    await db_session.commit()

    found = await license_service.find_by_account(db_session, "77000001", SERVER)
    status, reason = license_service.check_status(found)

    assert status == "not_started"
    assert reason


@pytest.mark.asyncio
async def test_validate_reports_not_started_over_http(client: AsyncClient, db_session):
    account = 77000002
    acc = await make_account(db_session, str(account))
    db_session.add(make_license(acc.id, license_key_for(account), starts_in_days=3))
    await db_session.commit()

    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))
    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == to_wire_status(LicenseStatus.NOT_STARTED)


# ---------------------------------------------------------------------------
# Multiple licenses on one account
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_find_by_account_prefers_a_usable_license(db_session):
    """A newer but already-expired license must not shadow a valid older one."""
    acc = await make_account(db_session, "77000003")
    now = utcnow()
    db_session.add(
        make_license(
            acc.id, license_key_for(77000003), expires_in_days=30, created_at=now - timedelta(days=10)
        )
    )
    db_session.add(
        make_license(
            acc.id,
            license_key_for(77000003) + "_new",
            expires_in_days=-1,
            created_at=now - timedelta(days=1),
        )
    )
    await db_session.commit()

    found = await license_service.find_by_account(db_session, "77000003", SERVER)
    assert found.key == license_key_for(77000003)
    # check_status returns the *internal* vocabulary; the wire mapping happens
    # later, in the endpoint.
    assert license_service.check_status(found)[0] == LicenseStatus.ACTIVE
    assert to_wire_status(LicenseStatus.ACTIVE) == STATUS_VALID


@pytest.mark.asyncio
async def test_find_by_account_falls_back_when_nothing_is_usable(db_session):
    """With only dead licenses the newest is returned so the EA gets a real reason."""
    acc = await make_account(db_session, "77000004")
    now = utcnow()
    db_session.add(
        make_license(
            acc.id, license_key_for(77000004) + "_old", status="revoked",
            created_at=now - timedelta(days=5),
        )
    )
    db_session.add(
        make_license(
            acc.id, license_key_for(77000004) + "_new", status="revoked",
            created_at=now - timedelta(days=1),
        )
    )
    await db_session.commit()

    found = await license_service.find_by_account(db_session, "77000004", SERVER)
    assert found.key.endswith("_new")
    assert license_service.check_status(found)[0] == "revoked"


@pytest.mark.asyncio
async def test_find_by_account_returns_none_when_absent(db_session):
    assert await license_service.find_by_account(db_session, "00000000", "nope") is None


# ---------------------------------------------------------------------------
# Naive-UTC conversion
# ---------------------------------------------------------------------------
def test_to_epoch_treats_naive_as_utc_not_local():
    """Regression: .timestamp() on a naive value used the local timezone."""
    # Naive on purpose -- that is exactly the shape read back from the database.
    naive = datetime(2027, 1, 1, 0, 0, 0)  # noqa: DTZ001
    assert to_epoch(naive) == 1798761600


def test_to_epoch_accepts_aware_datetimes():
    from datetime import UTC

    assert to_epoch(datetime(2027, 1, 1, tzinfo=UTC)) == 1798761600


# ---------------------------------------------------------------------------
# Version comparison
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("installed", "minimum", "expected"),
    [
        ("3.10", "3.10", True),
        ("3.11", "3.10", True),
        ("3.9", "3.10", False),
        ("3.10", "3.40", False),
        ("4.0", "3.99", True),
        ("3.10-beta", "3.10", True),  # leading digits tolerated
        ("3.10", "3.10-beta", True),
        ("", "3.10", False),  # fail closed
        ("garbage", "3.10", False),
        ("3.10", "garbage", False),
        (None, "3.10", False),
        ("3", "3.10", False),  # 3 < 3.10
    ],
)
def test_compare_version_fails_closed(installed, minimum, expected):
    assert compare_version(installed, minimum) is expected


# ---------------------------------------------------------------------------
# Transactional integrity
# ---------------------------------------------------------------------------
@pytest.fixture
async def admin_headers(db_session) -> dict:
    """Admin auth headers without going through the one-shot bootstrap route.

    The register endpoint only ever creates a single account, so tests must not
    depend on it being free.
    """
    username, password = "txnadmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    else:
        user.password_hash = hash_password(password)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


def _count_onboard_audits(db_session) -> int:
    return db_session.scalar(  # type: ignore[return-value]
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "ONBOARD_CLIENT")
    )


@pytest.mark.asyncio
async def test_failed_onboard_leaves_no_audit_entry(client: AsyncClient, db_session, admin_headers):
    """A rolled-back operation must not leave an audit row claiming it happened.

    ``create_audit_log`` used to commit, so the entry was persisted along with
    the client/account/license *before* the caller's IntegrityError handler could
    roll them back -- duplicate accounts produced 500s and phantom audit records.
    """
    payload = {
        "name": "Atomic Client",
        "contact": "atomic@x.com",
        "account_number": "66000001",
        "broker_server": "AtomicBroker-Live",
        "account_type": "real",
        "issue_license": True,
        "duration_type": "monthly",
        "duration_value": 1,
    }

    first = await client.post("/admin/clients/onboard", json=payload, headers=admin_headers)
    assert first.status_code == 200, first.text

    before = await _count_onboard_audits(db_session)

    duplicate = dict(payload, name="Impostor")
    second = await client.post("/admin/clients/onboard", json=duplicate, headers=admin_headers)
    assert second.status_code == 409, second.text

    after = await _count_onboard_audits(db_session)
    assert after == before, "a rejected onboard still wrote an audit entry"


@pytest.mark.asyncio
async def test_successful_onboard_does_write_its_audit_entry(client: AsyncClient, db_session, admin_headers):
    """Counterpart to the test above: the happy path must still be audited."""
    before = await _count_onboard_audits(db_session)

    resp = await client.post(
        "/admin/clients/onboard",
        json={
            "name": "Audited",
            "contact": "audited@x.com",
            "account_number": "66000002",
            "broker_server": "AuditedBroker-Live",
            "account_type": "real",
            "issue_license": True,
            "duration_type": "monthly",
            "duration_value": 1,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text

    after = await _count_onboard_audits(db_session)
    assert after == before + 1
