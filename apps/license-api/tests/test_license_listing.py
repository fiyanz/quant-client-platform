"""Server-side filtering and identity for the license list.

`GET /admin/licenses` used to accept no filter at all while the admin UI happily
sent `?status=...`. The parameter was dropped on the floor, the whole list came
back on every tab click, and the browser re-filtered it with rules of its own --
which is how a tab badge and the rows beneath it could disagree.

These pin that the server now decides both, and that they cannot drift apart.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select

from app.core.security import create_admin_token, hash_password
from app.models.models import Account, AdminUser, AuditLog, Client, License
from tests.test_license_validate import SERVER, seed_licensed_account

ADMIN_USERNAME = "filteradmin"


@pytest.fixture
async def admin_headers(db_session) -> dict:
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == ADMIN_USERNAME))
    if user is None:
        user = AdminUser(
            username=ADMIN_USERNAME, password_hash=hash_password("a-long-enough-password")
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(ADMIN_USERNAME)}"}


@pytest.fixture(autouse=True)
async def _clean(db_session):
    for model in (License, Account, Client, AuditLog):
        await db_session.execute(delete(model))
    await db_session.execute(delete(AdminUser).where(AdminUser.username == ADMIN_USERNAME))
    await db_session.commit()
    yield
    for model in (License, Account, Client, AuditLog):
        await db_session.execute(delete(model))
    await db_session.execute(delete(AdminUser).where(AdminUser.username == ADMIN_USERNAME))
    await db_session.commit()


async def _ids(client: AsyncClient, headers: dict, status: str | None) -> list[int]:
    query = {} if status is None else {"status": status}
    resp = await client.get("/admin/licenses", headers=headers, params=query)
    assert resp.status_code == 200, resp.text
    return [row["id"] for row in resp.json()]


@pytest.mark.asyncio
async def test_status_filter_is_applied_by_the_server(
    client: AsyncClient, db_session, admin_headers
):
    """The core regression: the parameter used to be ignored entirely."""
    active = await seed_licensed_account(db_session, 800001, status="active", valid_days=30)
    suspended = await seed_licensed_account(db_session, 800002, status="suspended", valid_days=30)
    revoked = await seed_licensed_account(db_session, 800003, status="revoked", valid_days=30)

    assert await _ids(client, admin_headers, "suspended") == [suspended.id]
    assert await _ids(client, admin_headers, "revoked") == [revoked.id]
    assert await _ids(client, admin_headers, "active") == [active.id]
    assert len(await _ids(client, admin_headers, "all")) == 3
    # Omitting the parameter must behave like "all", not break.
    assert len(await _ids(client, admin_headers, None)) == 3


@pytest.mark.asyncio
async def test_expired_is_derived_from_the_dates_not_the_stored_column(
    client: AsyncClient, db_session, admin_headers
):
    """A licence stored ``active`` whose clock ran out is expired, not active.

    Filtering on the raw column would have listed it as active while the
    validator refused to honour it.
    """
    stale = await seed_licensed_account(db_session, 800004, status="active", valid_days=-5)
    await seed_licensed_account(db_session, 800005, status="active", valid_days=30)

    assert stale.id not in await _ids(client, admin_headers, "active")
    assert await _ids(client, admin_headers, "expired") == [stale.id]


@pytest.mark.asyncio
async def test_expiring_is_a_subset_of_active(client: AsyncClient, db_session, admin_headers):
    soon = await seed_licensed_account(db_session, 800006, status="active", valid_days=3)
    later = await seed_licensed_account(db_session, 800007, status="active", valid_days=25)

    assert await _ids(client, admin_headers, "expiring") == [soon.id]
    # Same relationship as the dashboard's separate "Habis <= 7 Hari" card.
    assert set(await _ids(client, admin_headers, "active")) == {soon.id, later.id}


@pytest.mark.asyncio
async def test_unknown_status_is_rejected(client: AsyncClient, admin_headers):
    resp = await client.get("/admin/licenses", headers=admin_headers, params={"status": "bogus"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_counts_agree_with_the_filtered_lists(
    client: AsyncClient, db_session, admin_headers
):
    """The badge and the rows come from one expression, so they cannot disagree."""
    await seed_licensed_account(db_session, 800008, status="active", valid_days=30)
    await seed_licensed_account(db_session, 800009, status="active", valid_days=3)
    await seed_licensed_account(db_session, 800010, status="suspended", valid_days=30)
    await seed_licensed_account(db_session, 800011, status="active", valid_days=-2)

    resp = await client.get("/admin/licenses/counts", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    counts = resp.json()

    for bucket in ("active", "suspended", "revoked", "expired", "expiring"):
        assert counts[bucket] == len(await _ids(client, admin_headers, bucket)), (
            f"count for {bucket} disagrees with its own filtered list"
        )
    assert counts["all"] == len(await _ids(client, admin_headers, "all"))


@pytest.mark.asyncio
async def test_license_row_carries_whose_it_is(client: AsyncClient, db_session, admin_headers):
    """The table used to print an internal account id and nothing else."""
    lic = await seed_licensed_account(db_session, 800012, status="active", valid_days=30)

    resp = await client.get("/admin/licenses", headers=admin_headers)
    row = next(r for r in resp.json() if r["id"] == lic.id)

    assert row["account_number"] == "800012"
    assert row["broker_server"] == SERVER
    assert row["client_name"] == "Contract Test 800012"


@pytest.mark.asyncio
async def test_account_list_carries_the_client_name(
    client: AsyncClient, db_session, admin_headers
):
    """The accounts table used to show a bare client_id."""
    await seed_licensed_account(db_session, 800013, status="active", valid_days=30)

    resp = await client.get("/admin/accounts", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    row = next(r for r in resp.json() if r["account_number"] == "800013")

    assert row["client_name"] == "Contract Test 800013"
    assert row["client_id"]

