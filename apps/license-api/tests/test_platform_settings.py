"""Tests for persisted platform settings and the kill switch.

The kill switch is the emergency stop for all trading. It used to be an
in-memory mutation of the ``Settings`` object, so it silently reverted on
restart while the dashboard reported success. These tests pin the new behaviour.
"""

import time

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_admin_token, hash_password
from app.models.models import AdminUser, AppSetting
from app.services import app_settings, license_service


@pytest.fixture
async def admin_headers(db_session) -> dict:
    username, password = "settingsadmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    else:
        user.password_hash = hash_password(password)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


def _restart() -> None:
    """Simulate an API process restart by dropping the in-process cache."""
    app_settings.invalidate_cache()


@pytest.fixture(autouse=True)
async def _clean_settings_rows(db_session):
    """Each test starts from the environment defaults and leaves nothing behind.

    The database is shared in-memory across the suite, so a kill switch left on
    by one test would silently disable trading in the next one.
    """
    from sqlalchemy import delete

    await db_session.execute(delete(AppSetting))
    await db_session.commit()
    app_settings.invalidate_cache()
    yield
    await db_session.execute(delete(AppSetting))
    await db_session.commit()
    app_settings.invalidate_cache()


# ---------------------------------------------------------------------------
# Kill switch persistence
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_kill_switch_survives_a_restart(client: AsyncClient, db_session, admin_headers):
    resp = await client.post("/admin/settings/kill-switch?enabled=true", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["global_kill_switch"] is True

    row = await db_session.get(AppSetting, app_settings.KEY_KILL_SWITCH)
    assert row is not None, "the kill switch was not written to the database"
    assert row.value == "true"

    # A fresh process starts with an empty cache and no Settings mutation.
    _restart()
    assert await license_service.get_kill_switch(db_session) is True

    reread = await client.get("/admin/settings", headers=admin_headers)
    assert reread.json()["global_kill_switch"] is True


@pytest.mark.asyncio
async def test_kill_switch_defaults_to_the_environment_value(client: AsyncClient, db_session):
    _restart()
    assert await license_service.get_kill_switch(db_session) is bool(settings.GLOBAL_KILL_SWITCH)


@pytest.mark.asyncio
async def test_kill_switch_blocks_license_validation(client: AsyncClient, db_session, admin_headers):
    resp = await client.post("/admin/settings/kill-switch?enabled=true", headers=admin_headers)
    assert resp.status_code == 200

    body = {
        "account": "55000001",
        "timestamp": int(time.time()),
        "nonce": "0" * 32,
        "server": "SomeBroker-Live",
        "company": "Some Broker",
        "ea_version": "3.10",
        # Required since protocol v2. Without it Pydantic returns 422 and the
        # request never reaches the kill-switch check inside the handler.
        "terminal_id": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4",
    }
    validate = await client.post("/v1/license/validate", json=body)
    assert validate.status_code == 503
    assert "Kill switch" in validate.json()["detail"]

    # Release again: the database is shared across tests.
    released = await client.post("/admin/settings/kill-switch?enabled=false", headers=admin_headers)
    assert released.status_code == 200
    _restart()
    assert await license_service.get_kill_switch(db_session) is False


@pytest.mark.asyncio
async def test_reset_reverts_to_environment_values(client: AsyncClient, admin_headers):
    await client.post("/admin/settings/kill-switch?enabled=true", headers=admin_headers)
    reset = await client.post("/admin/settings/reset", headers=admin_headers)
    assert reset.status_code == 200, reset.text
    assert reset.json()["global_kill_switch"] is bool(settings.GLOBAL_KILL_SWITCH)


# ---------------------------------------------------------------------------
# Grace period
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_grace_period_override_reaches_the_ea_response(
    client: AsyncClient, db_session, admin_headers
):
    from tests.test_license_validate import (  # imported here to avoid a collection-time cycle
        build_body_and_headers,
        license_key_for,
        new_nonce,
        seed_licensed_account,
    )

    account = 55000002
    await seed_licensed_account(db_session, account)

    put = await client.put(
        "/admin/settings",
        json={
            "grace_period_hours": 36,
            "global_kill_switch": False,
            "timestamp_tolerance_seconds": 300,
            "rate_limit_per_minute": 30,
        },
        headers=admin_headers,
    )
    assert put.status_code == 200, put.text
    assert put.json()["grace_period_hours"] == 36

    nonce = new_nonce()
    body, headers = build_body_and_headers(license_key_for(account), account, nonce, int(time.time()))
    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 200, resp.text
    assert resp.json()["grace_hours"] == 36

    # Restore, since the database is shared across tests.
    await client.post("/admin/settings/reset", headers=admin_headers)


# ---------------------------------------------------------------------------
# Payload validation and auth
# ---------------------------------------------------------------------------
_BASE = {
    "grace_period_hours": 24,
    "global_kill_switch": False,
    "timestamp_tolerance_seconds": 300,
    "rate_limit_per_minute": 30,
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "override",
    [
        {"grace_period_hours": -1},
        {"timestamp_tolerance_seconds": 1},
        {"rate_limit_per_minute": 0},
        {"grace_period_hours": 24 * 365},
    ],
)
async def test_settings_payload_is_range_checked(client: AsyncClient, admin_headers, override):
    resp = await client.put("/admin/settings", json={**_BASE, **override}, headers=admin_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_settings_endpoints_require_authentication(client: AsyncClient):
    assert (await client.get("/admin/settings")).status_code == 401
    assert (await client.post("/admin/settings/kill-switch?enabled=true")).status_code == 401
    assert (await client.post("/admin/settings/reset")).status_code == 401
