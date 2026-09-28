"""Lifecycle tests for the tracked action items.

The bug these pin: the "Perlu Tindakan" panel used to be recomputed from rolling
windows, so items evaporated on their own after 24 hours and "renew this
licence" disappeared the instant it was renewed. Items must now persist with an
explicit open -> acknowledged -> resolved lifecycle.
"""

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.security import create_admin_token, hash_password
from app.models.models import (
    Account,
    ActionItem,
    ActionItemStatus,
    ActionItemType,
    AdminUser,
    AuditLog,
    Client,
    License,
    ValidationLog,
)
from app.services import action_detector, action_items

ADMIN_USERNAME = "actionadmin"
ADMIN_PASSWORD = "a-long-enough-password"
SERVER = "ICMarkets-Live08"
# Distinct from every other account number the suite uses, so the cleanup below
# can delete exactly these rows and never disturb another module's counts.
UNREGISTERED_ACCOUNT = "90007777"


@pytest.fixture(autouse=True)
async def _clean_action_items(db_session):
    """Action items and licences are shared across the suite; reset both so one
    test's detection cannot leak into the next one's counts.

    The admin row is removed too: /admin/auth/register only bootstraps while no
    admin exists, so a leftover user would break test_admin_full_workflow.
    """
    await db_session.execute(delete(ActionItem))
    await db_session.execute(delete(License))
    await db_session.execute(delete(Account))
    await db_session.execute(delete(Client))
    # validation_logs has no FK to accounts (account_number is a plain string) and
    # other modules count these rows, so delete by account number only.
    await db_session.execute(
        delete(ValidationLog).where(ValidationLog.account_number == UNREGISTERED_ACCOUNT)
    )
    # Audit rows first: acknowledge/resolve write one, and audit_logs.admin_id is
    # a real foreign key to admin_users.
    await db_session.execute(delete(AuditLog))
    await db_session.execute(
        delete(AdminUser).where(AdminUser.username == ADMIN_USERNAME)
    )
    await db_session.commit()
    yield
    await db_session.execute(delete(ActionItem))
    await db_session.execute(delete(AuditLog))
    await db_session.execute(
        delete(ValidationLog).where(ValidationLog.account_number == UNREGISTERED_ACCOUNT)
    )
    await db_session.execute(
        delete(AdminUser).where(AdminUser.username == ADMIN_USERNAME)
    )
    await db_session.commit()


async def _make_expiring_license(db_session, days_left: int) -> License:
    owner = Client(name="Expiry Co", contact="expiry@x.com")
    db_session.add(owner)
    await db_session.flush()
    acc = Account(
        account_number="44000001", broker_server=SERVER, account_type="real", client_id=owner.id
    )
    db_session.add(acc)
    await db_session.flush()
    now = utcnow()
    lic = License(
        account_id=acc.id,
        key="sk_live_lifecycle_test_0001",
        status="active",
        duration_type="monthly",
        duration_value=1,
        starts_at=now - timedelta(days=10),
        expires_at=now + timedelta(days=days_left),
    )
    db_session.add(lic)
    await db_session.commit()
    await db_session.refresh(lic)
    return lic


@pytest.fixture
async def admin_id(db_session) -> int:
    """A real admin id -- acknowledged_by / resolved_by are foreign keys."""
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == ADMIN_USERNAME))
    if user is None:
        user = AdminUser(username=ADMIN_USERNAME, password_hash=hash_password(ADMIN_PASSWORD))
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
    return user.id


@pytest.fixture
async def admin_headers(db_session, admin_id) -> tuple[dict, int]:
    return {"Authorization": f"Bearer {create_admin_token(ADMIN_USERNAME)}"}, admin_id


# ---------------------------------------------------------------------------
# Detection + upsert
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_detection_materialises_an_expiring_licence(db_session):
    lic = await _make_expiring_license(db_session, days_left=3)

    result = await action_items.sync(db_session, await action_detector.detect(db_session))
    assert result["opened"] >= 1

    item = await db_session.scalar(
        select(ActionItem).where(ActionItem.item_key == f"license:{lic.id}")
    )
    assert item is not None
    assert item.item_type == ActionItemType.LICENSE_EXPIRING
    assert item.status == ActionItemStatus.OPEN
    assert item.occurrence_count == 1
    assert item.detail and "44000001" in item.detail


@pytest.mark.asyncio
async def test_redetection_does_not_duplicate_it_bumps_the_count(db_session):
    await _make_expiring_license(db_session, days_left=3)

    await action_items.sync(db_session, await action_detector.detect(db_session))
    second = await action_items.sync(db_session, await action_detector.detect(db_session))

    rows = (await db_session.scalars(select(ActionItem))).all()
    assert len(rows) == 1, "re-detection created a duplicate row"
    assert second["opened"] == 0
    assert second["refreshed"] >= 1
    assert rows[0].occurrence_count == 2

# ---------------------------------------------------------------------------
# The unregistered-account detector had no coverage at all before this, which is
# why its missing time window went unnoticed for so long.
# ---------------------------------------------------------------------------
async def _make_unregistered_rejections(db_session, hours_ago: int) -> None:
    """Two rows, mimicking the retry the EA fires straight after a rejection."""
    when = utcnow() - timedelta(hours=hours_ago)
    for _ in range(2):
        db_session.add(
            ValidationLog(
                timestamp=when,
                account_number=UNREGISTERED_ACCOUNT,
                broker_server=SERVER,
                client_ip="203.0.113.9",
                ea_version="3.2",
                result="rejected",
                rejection_reason=action_detector.REASON_ACCOUNT_UNKNOWN,
            )
        )
    await db_session.commit()


@pytest.mark.asyncio
async def test_stale_unregistered_rejection_does_not_raise_an_item(db_session):
    """A logged rejection stops nagging once it falls outside the window.

    Without the window the detector asked "was this account EVER rejected as
    unregistered?", and because validation_logs is never pruned the answer stayed
    yes forever. The item could therefore never auto-resolve and came back every
    time an operator marked it done -- even though the account had since been
    registered and there was nothing left to do.
    """
    await _make_unregistered_rejections(db_session, hours_ago=48)

    detected = await action_detector.detect(db_session)
    assert not [
        d for d in detected if d.item_type == ActionItemType.UNREGISTERED_ACCOUNT
    ], "a two-day-old rejection must not keep raising an action item"


@pytest.mark.asyncio
async def test_recent_unregistered_rejection_still_raises_an_item(db_session):
    """The window narrows the detector; it must not silence it."""
    await _make_unregistered_rejections(db_session, hours_ago=1)

    detected = await action_detector.detect(db_session)
    match = [d for d in detected if d.item_type == ActionItemType.UNREGISTERED_ACCOUNT]
    assert len(match) == 1
    assert match[0].item_key == f"unregistered:{UNREGISTERED_ACCOUNT}@{SERVER}"




# ---------------------------------------------------------------------------
# The behaviour that was broken: handled items must not vanish
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_handled_item_is_resolved_not_deleted(db_session):
    """Renewing the licence must keep the item visible as resolved."""
    lic = await _make_expiring_license(db_session, days_left=2)
    await action_items.sync(db_session, await action_detector.detect(db_session))

    # Operator renews: expiry moves outside the 7-day window.
    lic.expires_at = utcnow() + timedelta(days=90)
    await db_session.commit()

    result = await action_items.sync(db_session, await action_detector.detect(db_session))
    assert result["auto_resolved"] == 1

    stored = await db_session.scalar(
        select(ActionItem).where(ActionItem.item_key == f"license:{lic.id}")
    )
    assert stored is not None, "the item was deleted instead of resolved"
    assert stored.status == ActionItemStatus.RESOLVED
    assert stored.resolved_at is not None
    assert stored.occurrence_count == 1, "history of the original detection was lost"


@pytest.mark.asyncio
async def test_resolved_item_reappears_as_a_second_occurrence(db_session):
    lic = await _make_expiring_license(db_session, days_left=2)
    await action_items.sync(db_session, await action_detector.detect(db_session))

    lic.expires_at = utcnow() + timedelta(days=90)
    await db_session.commit()
    await action_items.sync(db_session, await action_detector.detect(db_session))

    # Client slips back into the 7-day window.
    lic.expires_at = utcnow() + timedelta(days=2)
    await db_session.commit()
    await action_items.sync(db_session, await action_detector.detect(db_session))

    rows = (await db_session.scalars(select(ActionItem))).all()
    assert len(rows) == 1, "a recurrence should reuse the same row, not duplicate it"
    # Detection is not allowed to re-open a row the operator closed. The panel
    # re-runs detection on a schedule, so a condition that keeps holding would
    # otherwise undo "done" seconds after it was clicked, and the panel would
    # never stay clear.
    assert rows[0].status == ActionItemStatus.RESOLVED
    # The recurrence is still recorded: the operator can see the condition kept
    # occurring after they handled it.
    assert rows[0].occurrence_count == 2

    # Re-opening is still possible, but only as a deliberate action.
    await action_items.reopen(db_session, rows[0].id)
    assert (await db_session.get(ActionItem, rows[0].id)).status == ActionItemStatus.OPEN
    assert rows[0].resolved_at is None


# ---------------------------------------------------------------------------
# acknowledge / resolve / reopen
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_acknowledge_records_the_admin_and_keeps_the_item_listed(
    db_session, admin_id
):
    await _make_expiring_license(db_session, days_left=3)
    await action_items.sync(db_session, await action_detector.detect(db_session))
    item = await db_session.scalar(select(ActionItem))

    await action_items.acknowledge(db_session, item.id, admin_id=admin_id)

    acked = await action_items.list_items(db_session, ActionItemStatus.ACKNOWLEDGED)
    assert [i.id for i in acked] == [item.id]
    assert acked[0].acknowledged_by == admin_id
    assert acked[0].acknowledged_at is not None

    # It must NOT appear in the open list any more.
    assert await action_items.list_items(db_session, ActionItemStatus.OPEN) == []


@pytest.mark.asyncio
async def test_acknowledge_survives_redetection(db_session, admin_id):
    await _make_expiring_license(db_session, days_left=3)
    await action_items.sync(db_session, await action_detector.detect(db_session))
    item = await db_session.scalar(select(ActionItem))
    await action_items.acknowledge(db_session, item.id, admin_id=admin_id)

    await action_items.sync(db_session, await action_detector.detect(db_session))

    refreshed = await db_session.get(ActionItem, item.id)
    assert refreshed.status == ActionItemStatus.ACKNOWLEDGED, (
        "an acknowledged item should not silently return to the open queue"
    )


@pytest.mark.asyncio
async def test_reopen_restores_open_state(db_session, admin_id):
    await _make_expiring_license(db_session, days_left=2)
    await action_items.sync(db_session, await action_detector.detect(db_session))
    item = await db_session.scalar(select(ActionItem))

    await action_items.resolve(db_session, item.id, admin_id=admin_id)
    assert (await db_session.get(ActionItem, item.id)).status == ActionItemStatus.RESOLVED

    await action_items.reopen(db_session, item.id)
    reopened = await db_session.get(ActionItem, item.id)
    assert reopened.status == ActionItemStatus.OPEN
    assert reopened.resolved_at is None


# ---------------------------------------------------------------------------
# Endpoint surface
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_action_items_endpoints_and_dashboard_adapter(
    client: AsyncClient, db_session, admin_headers
):
    headers, admin_id = admin_headers
    await _make_expiring_license(db_session, days_left=3)

    # Detection is explicit. The dashboard panel used to materialise items as a
    # side effect of being read, which meant simply loading the page could change
    # an item's status.
    synced = await client.post("/admin/action-items/sync", headers=headers)
    assert synced.status_code == 200, synced.text

    dash = await client.get("/admin/dashboard/action-needed", headers=headers)
    assert dash.status_code == 200, dash.text
    body = dash.json()
    assert body["open_count"] == 1
    assert body["total_actions"] == 1
    assert body["resolved_count"] == 0
    assert len(body["expiring_licenses"]) == 1
    entry = body["expiring_licenses"][0]
    assert entry["status"] == "open"
    assert entry["detail"]["account_number"] == "44000001"

    listed = await client.get("/admin/action-items?status=open", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["counts"] == {"open": 1, "acknowledged": 0, "resolved": 0}
    item_id = listed.json()["items"][0]["id"]

    acked = await client.post(f"/admin/action-items/{item_id}/acknowledge", headers=headers)
    assert acked.status_code == 200, acked.text
    assert acked.json()["status"] == "acknowledged"
    assert acked.json()["acknowledged_by"] == admin_id

    bad = await client.get("/admin/action-items?status=nonsense", headers=headers)
    assert bad.status_code == 422

    missing = await client.post("/admin/action-items/999999/resolve", headers=headers)
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_panel_keeps_handled_items_visible_after_renewal(
    client: AsyncClient, db_session, admin_headers
):
    """The regression: renewing used to make the item disappear entirely."""
    headers, _ = admin_headers
    lic = await _make_expiring_license(db_session, days_left=2)

    await client.post("/admin/action-items/sync", headers=headers)
    first = await client.get("/admin/dashboard/action-needed", headers=headers)
    assert first.json()["open_count"] == 1

    lic.expires_at = utcnow() + timedelta(days=90)
    await db_session.commit()

    await client.post("/admin/action-items/sync", headers=headers)
    second = await client.get("/admin/dashboard/action-needed", headers=headers)
    body = second.json()
    assert body["open_count"] == 0, "resolved item should leave the open queue"
    assert body["resolved_count"] == 1, "but it must remain visible as handled"
    resolved = body["resolved_recently"][0]
    assert resolved["item_key"] == f"license:{lic.id}"
    assert resolved["resolved_at"] is not None


@pytest.mark.asyncio
async def test_action_items_endpoints_require_authentication(client: AsyncClient):
    assert (await client.get("/admin/action-items")).status_code == 401
    assert (await client.post("/admin/action-items/1/acknowledge")).status_code == 401


@pytest.mark.asyncio
async def test_transitions_are_persisted_to_the_audit_log(
    client: AsyncClient, db_session, engine, admin_headers
):
    """The audit entry must survive the request.

    ``create_audit_log`` only stages the row inside the caller's transaction. The
    transition helpers commit before it is written, so without a second commit
    the entry was rolled back with the session and every acknowledge/resolve left
    no trace at all. A test sharing the session could not see this -- it has to
    assert against a *fresh* session.
    """
    headers, admin_id = admin_headers
    await _make_expiring_license(db_session, days_left=3)
    await client.post("/admin/action-items/sync", headers=headers)
    item_id = (await client.get("/admin/action-items?status=open", headers=headers)).json()[
        "items"
    ][0]["id"]

    await client.post(f"/admin/action-items/{item_id}/acknowledge", headers=headers)
    await client.post(f"/admin/action-items/{item_id}/resolve", headers=headers)
    await client.post(f"/admin/action-items/{item_id}/reopen", headers=headers)

    verifier = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with verifier() as fresh:
        actions = list(await fresh.scalars(select(AuditLog.action).order_by(AuditLog.id)))
        targets = list(await fresh.scalars(select(AuditLog.target).order_by(AuditLog.id)))
        admins = list(await fresh.scalars(select(AuditLog.admin_id).order_by(AuditLog.id)))

    assert "ACKNOWLEDGE_ACTION_ITEM" in actions
    assert "RESOLVE_ACTION_ITEM" in actions
    assert "REOPEN_ACTION_ITEM" in actions
    assert all(t == f"ActionItem:{item_id}" for t in targets)
    assert all(a == admin_id for a in admins)


@pytest.mark.asyncio
async def test_deleting_an_account_takes_its_licenses_with_it(
    client: AsyncClient, db_session, admin_headers
):
    """An account could not be deleted while it still had a licence.

    ``licenses.account_id`` has no ON DELETE CASCADE, so the delete raised
    ForeignKeyViolation and the UI showed a generic failure naming neither the
    blocking row nor the reason. The endpoint now removes the licences first and
    reports how many went with the account.
    """
    headers, _ = admin_headers
    lic = await _make_expiring_license(db_session, days_left=5)
    account_id = lic.account_id

    deleted = await client.delete(f"/admin/accounts/{account_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted_licenses"] == 1

    # Read through a fresh session so this is the committed state, not the
    # session the test has been writing through.
    verifier = async_sessionmaker(db_session.bind, class_=AsyncSession, expire_on_commit=False)
    async with verifier() as fresh:
        assert await fresh.get(Account, account_id) is None
        gone = await fresh.scalars(select(License).where(License.account_id == account_id))
        assert gone.all() == []


@pytest.mark.asyncio
async def test_deleting_an_account_without_licenses_reports_zero(
    client: AsyncClient, db_session, admin_headers
):
    headers, _ = admin_headers
    owner = Client(name="No Licence Co", contact="none@x.com")
    db_session.add(owner)
    await db_session.flush()
    acc = Account(
        account_number="44000099", broker_server=SERVER, account_type="real", client_id=owner.id
    )
    db_session.add(acc)
    await db_session.commit()
    acc_id = acc.id

    deleted = await client.delete(f"/admin/accounts/{acc_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted_licenses"] == 0
