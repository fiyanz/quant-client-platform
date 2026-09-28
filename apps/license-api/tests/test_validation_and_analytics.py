"""Tests for request validation and the dashboard trend aggregation.

Two regressions are pinned here:

* ``duration_type`` used to be a free-form string, so a typo fell through
  ``calculate_expiry()`` and produced a license that was already expired on
  creation -- with no error shown anywhere.
* ``/dashboard/trend`` used to load every matching validation row into Python and
  bucket it there. It is now aggregated in SQL, so the bucketing has to be
  verified against real rows rather than assumed.
"""

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.clock import utcnow
from app.core.security import create_admin_token, hash_password
from app.models.models import Account, AdminUser, Client, ValidationLog
from app.schemas.license import LicenseCreate, LicenseRenew
from app.services.license_service import calculate_expiry
from tests.test_license_validate import SERVER


@pytest.fixture
async def admin_headers(db_session) -> dict:
    username, password = "analyticsadmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    else:
        user.password_hash = hash_password(password)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


async def _add_account(db_session, number: str, name: str) -> None:
    owner = Client(name=name, contact=f"{number}@x.com")
    db_session.add(owner)
    await db_session.flush()
    db_session.add(
        Account(
            account_number=number,
            broker_server=SERVER,
            account_type="real",
            client_id=owner.id,
        )
    )
    await db_session.flush()


def _log(number: str, ip: str, result: str, when) -> ValidationLog:
    return ValidationLog(
        account_number=number,
        broker_server=SERVER,
        client_ip=ip,
        ea_version="3.10",
        result=result,
        timestamp=when,
    )


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("duration_type", ["daily", "monthly", "yearly"])
def test_license_create_accepts_known_duration_types(duration_type: str):
    schema = LicenseCreate(account_id=1, duration_type=duration_type, duration_value=1)
    assert schema.duration_type == duration_type


@pytest.mark.parametrize("typo", ["monthely", "Month", "monthlyy", "annual", "", "DAILY "])
def test_license_create_rejects_typoed_duration_type(typo: str):
    """A typo used to issue a license that expired the instant it was created."""
    with pytest.raises(ValueError):
        LicenseCreate(account_id=1, duration_type=typo, duration_value=1)


@pytest.mark.parametrize("value", [0, -1, -365, 366, 10_000])
def test_license_create_rejects_out_of_range_duration(value: int):
    with pytest.raises(ValueError):
        LicenseCreate(account_id=1, duration_type="monthly", duration_value=value)


def test_license_renew_rejects_out_of_range_duration():
    """A renewal extends from the current expiry, so an unbounded value is a
    typo waiting to add decades to a client's term."""
    assert LicenseRenew(duration_type="yearly", duration_value=365).duration_value == 365
    with pytest.raises(ValueError):
        LicenseRenew(duration_type="yearly", duration_value=366)
    with pytest.raises(ValueError):
        LicenseRenew(duration_type="yearly", duration_value=0)


def test_calculate_expiry_raises_instead_of_silently_returning_start():
    start = utcnow()
    with pytest.raises(ValueError):
        calculate_expiry(start, "monthely", 1)
    with pytest.raises(ValueError):
        calculate_expiry(start, "monthly", 0)


def test_calculate_expiry_extends_correctly():
    start = utcnow()
    assert calculate_expiry(start, "daily", 10) == start + timedelta(days=10)
    assert calculate_expiry(start, "monthly", 1) > start
    assert calculate_expiry(start, "yearly", 1) > start + timedelta(days=364)


# ---------------------------------------------------------------------------
# Account field validation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_account_endpoint_rejects_malformed_account_number(client: AsyncClient, admin_headers):
    resp = await client.post(
        "/admin/accounts",
        json={
            "account_number": "bad number with spaces!",
            "broker_server": "TestBroker-Live",
            "account_type": "real",
            "client_id": 1,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_account_endpoint_strips_surrounding_whitespace(client: AsyncClient, admin_headers):
    """A stray space would otherwise create an account that never validates."""
    created = await client.post(
        "/admin/clients", json={"name": "Whitespace", "contact": "ws@x.com"}, headers=admin_headers
    )
    assert created.status_code == 200, created.text
    client_id = created.json()["id"]

    resp = await client.post(
        "/admin/accounts",
        json={
            "account_number": "  88000001  ",
            "broker_server": "  TestBroker-Live  ",
            "account_type": "real",
            "client_id": client_id,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["account_number"] == "88000001"
    assert resp.json()["broker_server"] == "TestBroker-Live"


# ---------------------------------------------------------------------------
# Trend aggregation (now done in SQL)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_trend_buckets_are_computed_in_sql(client: AsyncClient, db_session, admin_headers):
    """Bucketing is verified as a *delta*.

    The test database is shared across the suite, so other tests have already
    written validation rows into the current hour. Asserting absolute totals
    would make this test depend on execution order.
    """
    await _add_account(db_session, "77000100", "Trend")

    before = (await client.get("/admin/dashboard/trend?range=24h", headers=admin_headers)).json()["points"]

    hour_anchor = utcnow().replace(minute=0, second=0, microsecond=0)
    db_session.add_all([
        # current hour: 2 accepted, 1 rejected
        _log("77000100", "10.0.0.1", "active", hour_anchor + timedelta(minutes=1)),
        _log("77000100", "10.0.0.1", "active", hour_anchor + timedelta(minutes=2)),
        _log("77000100", "10.0.0.2", "rejected", hour_anchor + timedelta(minutes=3)),
        # previous hour: 1 accepted
        _log("77000100", "10.0.0.1", "active", hour_anchor - timedelta(hours=1)),
    ])
    await db_session.commit()

    resp = await client.get("/admin/dashboard/trend?range=24h", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    after = resp.json()["points"]
    assert len(after) == 24

    def delta(index: int) -> tuple[int, int]:
        return (
            after[index]["accepted"] - before[index]["accepted"],
            after[index]["rejected"] - before[index]["rejected"],
        )

    assert delta(-1) == (2, 1), "current hour should gain 2 accepted and 1 rejected"
    assert delta(-2) == (1, 0), "previous hour should gain 1 accepted"

    # Empty buckets are still emitted so the chart has no gaps, and totals stay
    # self-consistent.
    assert all({"label", "timestamp", "accepted", "rejected", "total"} <= set(p) for p in after)
    assert all(p["total"] == p["accepted"] + p["rejected"] for p in after)


@pytest.mark.asyncio
async def test_trend_7d_returns_seven_daily_points(client: AsyncClient, admin_headers):
    resp = await client.get("/admin/dashboard/trend?range=7d", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    points = resp.json()["points"]
    assert len(points) == 7
    assert all(p["total"] == p["accepted"] + p["rejected"] for p in points)


@pytest.mark.asyncio
async def test_trend_rejects_an_unknown_range(client: AsyncClient, admin_headers):
    resp = await client.get("/admin/dashboard/trend?range=30d", headers=admin_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_action_needed_resolves_multi_ip_names(client: AsyncClient, db_session, admin_headers):
    await _add_account(db_session, "77000200", "Multi 0")
    await _add_account(db_session, "77000201", "Multi 1")

    an_hour_ago = utcnow() - timedelta(hours=1)
    for index in range(2):
        number = f"7700020{index}"
        for ip in ("10.1.0.1", "10.1.0.2"):
            db_session.add(_log(number, ip, "active", an_hour_ago))
    await db_session.commit()

    # Detection is explicit; the dashboard panel is read-only. It used to
    # materialise items as a side effect of being read.
    synced = await client.post("/admin/action-items/sync", headers=admin_headers)
    assert synced.status_code == 200, synced.text
    resp = await client.get("/admin/dashboard/action-needed", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    anomalies = resp.json()["anomalies"]

    # Items are now persisted rows; the condition-specific fields live under
    # "detail" and the type moved to "item_type".
    ours = [
        a
        for a in anomalies
        if a["item_type"] == "multi_ip"
        and a["detail"]["account_number"].startswith("7700020")
    ]
    assert len(ours) == 2
    for anomaly in ours:
        assert anomaly["status"] == "open"
        assert anomaly["item_key"] == f"account:{anomaly['detail']['account_number']}"
        assert anomaly["detail"]["ip_count"] == 2
        assert anomaly["detail"]["unique_ips"] == ["10.1.0.1", "10.1.0.2"]
        assert anomaly["detail"]["client_name"].startswith("Multi ")
