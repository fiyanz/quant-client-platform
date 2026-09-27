"""Onboarding is broker-agnostic.

Clients may use any broker; the licence is bound to the account number plus the
broker server the terminal reports. These tests pin that behaviour, and the
``client_id`` filter that the admin UI was already sending but the backend was
silently ignoring.
"""

import time

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import create_admin_token, hash_password
from app.models.models import Account, AdminUser

# Deliberately not the Valbury/IC Markets names used in the docs or test
# vectors, to prove no broker is special-cased anywhere.
OTHER_BROKERS = [
    ("ICMarkets-Live08", "International Capital Markets Pty Ltd"),
    ("Pepperstone-MT5-Live02", "Pepperstone Markets"),
    ("XM-Standard-Real 20", "XM Limited"),
    ("BrokerTec-Server", "BrokerTec"),
]


@pytest.fixture
async def admin_headers(db_session) -> dict:
    username, password = "brokeradmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    else:
        user.password_hash = hash_password(password)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


@pytest.mark.asyncio
@pytest.mark.parametrize(("server", "company"), OTHER_BROKERS)
async def test_onboard_accepts_any_broker(client: AsyncClient, admin_headers, server, company):
    """No IB link, no allowlist: any broker that reports a valid server name works."""
    payload = {
        "name": f"Client {server}",
        "contact": "c@example.com",
        "account_number": "51000001",
        "broker_server": server,
        "account_type": "real",
        "issue_license": True,
        "duration_type": "monthly",
        "duration_value": 1,
    }
    resp = await client.post("/admin/clients/onboard", json=payload, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["account"]["broker_server"] == server
    assert resp.json()["license"]["key"].startswith("sk_live_")

    # And that licence actually validates for a terminal on that broker.
    from app.core.security import compute_hmac_sha256, verify_request_signature

    key = resp.json()["license"]["key"]
    nonce = "0" * 32
    timestamp = int(time.time())
    terminal_id = "b1b2c3d4e5f6b1b2"
    message = f"51000001|{timestamp}|{nonce}|{server}|{company}|3.20|{terminal_id}"
    assert verify_request_signature(
        "51000001", timestamp, nonce, server, company, "3.20", terminal_id, key,
        compute_hmac_sha256(key, message),
    ) is True


@pytest.mark.asyncio
async def test_account_response_has_no_ib_field(client: AsyncClient, db_session, admin_headers):
    """The column is gone; the API must not still advertise it."""
    from app.models.models import Client

    owner = Client(name="NoIB", contact="noib@x.com")
    db_session.add(owner)
    await db_session.flush()
    db_session.add(
        Account(
            account_number="51000002",
            broker_server="AnyBroker-Live",
            account_type="real",
            client_id=owner.id,
        )
    )
    await db_session.commit()

    listed = await client.get("/admin/accounts", headers=admin_headers)
    assert listed.status_code == 200
    row = next(r for r in listed.json() if r["account_number"] == "51000002")
    assert "ib_verified" not in row


@pytest.mark.asyncio
async def test_client_id_filter_actually_filters(client: AsyncClient, db_session, admin_headers):
    """The UI has always sent ?client_id=; the endpoint used to ignore it."""
    from app.models.models import Client

    client_ids = {}
    for name in ("Alpha", "Beta"):
        owner = Client(name=name, contact=f"{name.lower()}@x.com")
        db_session.add(owner)
        await db_session.flush()
        client_ids[name] = owner.id
        db_session.add(
            Account(
                account_number=f"5200000{0 if name == 'Alpha' else 1}",
                broker_server="FilterBroker-Live",
                account_type="real",
                client_id=owner.id,
            )
        )
    await db_session.commit()

    alpha = await client.get(f"/admin/accounts?client_id={client_ids['Alpha']}", headers=admin_headers)
    assert alpha.status_code == 200
    numbers = {row["account_number"] for row in alpha.json()}
    assert numbers == {"52000000"}, f"filter leaked other clients: {numbers}"

    unfiltered = await client.get("/admin/accounts", headers=admin_headers)
    assert len(unfiltered.json()) >= 2
