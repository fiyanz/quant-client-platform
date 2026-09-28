"""Tests for the copier service.

The failures that matter here cost a client money, so the tests are about the
things that must never happen: a duplicate signal opening two positions, an
unauthenticated caller publishing, and a slave reading a stream it has no licence
for.
"""

from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.api.deps import get_db
from app.copier.main import app as copier_app
from app.core.clock import utcnow
from app.core.config import settings
from app.models.models import Account, Client, CopySignal, License
from tests.test_license_validate import (
    EA_VERSION,  # noqa: F401  (keeps fixtures consistent)
)

MASTER_KEY = "master-key-for-tests-0123456789"
MASTER_ACCOUNT = "55000001"
MASTER_SERVER = "Exness-MT5Trial17"
SLAVE_KEY = "sk_live_copier_slave_0001"


@pytest.fixture
async def client(db_session):
    """Bound to the copier ASGI app, not the main one.

    The copier is deployed as its own process on its own port. Exercising it
    through the main app would test a wiring that production does not have, and
    would tempt someone into mounting it on the API port too, which is the
    separation the design is for.
    """

    async def override_get_db():
        yield db_session

    copier_app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=copier_app), base_url="http://test"
    ) as c:
        yield c
    copier_app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
async def _clean(db_session):
    """Clear the rows this module owns.

    Deliberately does not touch admin_users: audit_logs and action_items from
    other modules reference it with no cascade, so deleting it broke every test
    here whenever another file ran first. Nothing in this module creates an admin,
    so there is nothing to clean.
    """
    for model in (CopySignal, License, Account, Client):
        await db_session.execute(delete(model))
    await db_session.commit()
    # Fail closed is the default; each test opts in explicitly.
    settings.COPIER_MASTER_KEY = MASTER_KEY


@pytest.fixture
async def master_account(db_session) -> int:
    owner = Client(name="Master Co", contact="master@x.com")
    db_session.add(owner)
    await db_session.flush()
    acc = Account(
        account_number=MASTER_ACCOUNT,
        broker_server=MASTER_SERVER,
        account_type="real",
        client_id=owner.id,
    )
    db_session.add(acc)
    await db_session.commit()
    return acc.id


@pytest.fixture
async def slave_license(db_session, master_account) -> str:
    now = utcnow()
    lic = License(
        account_id=master_account,
        key=SLAVE_KEY,
        status="active",
        duration_type="monthly",
        duration_value=1,
        starts_at=now - timedelta(days=1),
        expires_at=now + timedelta(days=30),
    )
    db_session.add(lic)
    await db_session.commit()
    return SLAVE_KEY


def _publish_body(signal_key: str, action: str = "open") -> dict:
    return {
        "signal_key": signal_key,
        "action": action,
        "symbol": "XAUUSDm",
        "magic": 20260922,
        "volume": 0.01,
        "sl": 3300.5,
        "tp": 3350.0,
        "comment": "master-ticket-1",
        "sent_at": int(utcnow().timestamp()),
    }


def _publish_headers() -> dict:
    return {"X-Master-Key": MASTER_KEY}


def _query(**extra) -> dict:
    q = {"master_account": MASTER_ACCOUNT, "master_server": MASTER_SERVER, **extra}
    return q


# --- authentication -------------------------------------------------------


@pytest.mark.asyncio
async def test_publish_requires_the_master_key(client: AsyncClient, master_account):
    resp = await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("key-noauth-01")
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_publish_fails_closed_when_no_key_is_configured(
    client: AsyncClient, master_account
):
    """An unset key must reject, never accept: a half-configured deploy cannot be
    pushed signals by anyone who finds the port."""
    settings.COPIER_MASTER_KEY = ""
    resp = await client.post(
        "/v1/copier/signal",
        params=_query(),
        json=_publish_body("key-noconfig-01"),
        headers={"X-Master-Key": "anything"},
    )
    assert resp.status_code == 503


@pytest.mark.asyncio
async def test_poll_requires_a_license(client: AsyncClient, master_account, slave_license):
    resp = await client.get("/v1/copier/signals", params=_query())
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_poll_rejects_an_unknown_license(client: AsyncClient, master_account, slave_license):
    resp = await client.get(
        "/v1/copier/signals", params=_query(), headers={"X-License-Key": "sk_live_not_real"}
    )
    assert resp.status_code == 401


# --- deduplication --------------------------------------------------------


@pytest.mark.asyncio
async def test_the_same_signal_key_is_stored_once(
    client: AsyncClient, db_session, master_account
):
    """A master retrying after a timeout must not create a second entry, because
    every slave would then open a second position for the same trade."""
    first = await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("dup-key-0001"), headers=_publish_headers()
    )
    assert first.status_code == 200
    assert first.json()["created"] is True

    second = await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("dup-key-0001"), headers=_publish_headers()
    )
    assert second.status_code == 200
    assert second.json()["created"] is False, "a retry is success, not a conflict"

    rows = (await db_session.scalars(select(CopySignal))).all()
    assert len(rows) == 1


# --- polling --------------------------------------------------------------


@pytest.mark.asyncio
async def test_slave_receives_signals_in_order_and_advances_its_cursor(
    client: AsyncClient, master_account, slave_license
):
    await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("order-key-0001"), headers=_publish_headers()
    )
    await client.post(
        "/v1/copier/signal",
        params=_query(),
        json=_publish_body("order-key-0002", action="close"),
        headers=_publish_headers(),
    )

    first = await client.get(
        "/v1/copier/signals", params=_query(), headers={"X-License-Key": SLAVE_KEY}
    )
    assert first.status_code == 200
    body = first.json()
    assert [s["action"] for s in body["signals"]] == ["open", "close"]
    cursor = body["cursor"]
    assert cursor > 0

    # A second poll from the same cursor returns nothing, which is what makes a
    # repeated poll after a dropped response safe.
    again = await client.get(
        "/v1/copier/signals",
        params=_query(since=cursor),
        headers={"X-License-Key": SLAVE_KEY},
    )
    assert again.json()["signals"] == []
    assert again.json()["cursor"] == cursor


@pytest.mark.asyncio
async def test_allow_open_false_withholds_entries_but_keeps_closes(
    client: AsyncClient, master_account, slave_license
):
    """A slave that must not open anything still needs to be able to get out."""
    await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("gate-key-0001"), headers=_publish_headers()
    )
    await client.post(
        "/v1/copier/signal",
        params=_query(),
        json=_publish_body("gate-key-0002", action="close"),
        headers=_publish_headers(),
    )

    resp = await client.get(
        "/v1/copier/signals",
        params=_query(allow_open="false"),
        headers={"X-License-Key": SLAVE_KEY},
    )
    assert resp.status_code == 200
    actions = [s["action"] for s in resp.json()["signals"]]
    assert "open" not in actions
    assert "close" in actions


@pytest.mark.asyncio
async def test_signals_are_scoped_to_one_master(client: AsyncClient, db_session, master_account, slave_license):
    """Account numbers repeat across brokers. A slave must only see the stream it
    was configured for."""
    other_owner = Client(name="Other Co", contact="other@x.com")
    db_session.add(other_owner)
    await db_session.flush()
    other = Account(
        account_number=MASTER_ACCOUNT,
        broker_server="ICMarkets-Live08",
        account_type="real",
        client_id=other_owner.id,
    )
    db_session.add(other)
    await db_session.commit()

    await client.post(
        "/v1/copier/signal", params=_query(), json=_publish_body("scope-key-0001"), headers=_publish_headers()
    )

    resp = await client.get(
        "/v1/copier/signals",
        params={"master_account": MASTER_ACCOUNT, "master_server": "ICMarkets-Live08"},
        headers={"X-License-Key": SLAVE_KEY},
    )
    assert resp.json()["signals"] == []


@pytest.mark.asyncio
async def test_unknown_master_is_not_found(client: AsyncClient, master_account):
    resp = await client.post(
        "/v1/copier/signal",
        params={"master_account": "99999999", "master_server": "Nope"},
        json=_publish_body("unknown-master-1"),
        headers=_publish_headers(),
    )
    assert resp.status_code == 404


# --- symbol normalisation --------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # The whole point: a case-folded suffix becomes a symbol that does not
        # exist, so the slave cannot open the position the signal describes.
        ("XAUUSDm", "XAUUSDm"),
        ("GOLDm", "GOLDm"),
        ("US30m", "US30m"),
        ("XAUUSD", "XAUUSD"),
        ("XAUUSD.m", "XAUUSD.m"),
        ("XAUUSD.z", "XAUUSD.z"),
        ("EURUSD.pro", "EURUSD.pro"),
        ("  XAUUSD  ", "XAUUSD"),
        # Already lowercase: MT5 treats the suffix as case-sensitive, so folding
        # it would invent a different symbol rather than normalise one.
        ("xauusdm", "xauusdm"),
    ],
)
def test_symbol_normalisation_preserves_broker_suffix(raw, expected):
    from app.copier.schemas import SignalPublish

    got = SignalPublish(signal_key="abcdefgh12345678", action="open", symbol=raw, sent_at=1).symbol
    assert got == expected
