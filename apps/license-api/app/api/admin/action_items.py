from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import ActionItemStatus, AdminUser
from app.services import action_items
from app.services.admin_service import create_audit_log

router = APIRouter()

VALID_STATUSES = {ActionItemStatus.OPEN, ActionItemStatus.ACKNOWLEDGED, ActionItemStatus.RESOLVED, "all"}


@router.get("")
async def list_action_items(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
    status: str = Query("open", description="open | acknowledged | resolved | all"),
):
    """Tracked action items, newest detection first.

    ``resolved`` is limited to a recent window; the rows are retained regardless.
    """
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail=f"status harus salah satu dari: {sorted(VALID_STATUSES)}")

    items = await action_items.list_items(db, status_filter=status)
    counts = await action_items.counts_by_status(db)
    return {
        "counts": counts,
        "items": [action_items.to_payload(item) for item in items],
    }


@router.post("/sync")
async def sync_action_items(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    """Re-run detection and reconcile with stored items.

    Also performed automatically by ``GET /admin/dashboard/action-needed``; this
    endpoint exists so the panel can be refreshed without the legacy payload.
    """
    from app.services import action_detector

    result = await action_items.sync(db, await action_detector.detect(db))
    return {"status": "success", **result}


async def _transition(db, item_id, current_user, action, audit_action):
    item = await action(db, item_id, current_user.id)
    if item is None:
        raise HTTPException(status_code=404, detail="Action item tidak ditemukan.")
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action=audit_action,
        target=f"ActionItem:{item.id}",
        details=f"{item.item_type}/{item.item_key} -> {item.status}",
    )
    # create_audit_log only stages the row; without this commit the entry would be
    # rolled back with the session and the trail would silently lose every
    # acknowledge/resolve.
    await db.commit()
    return action_items.to_payload(item)


@router.post("/{item_id}/acknowledge")
async def acknowledge_action_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    """Mark as seen. The item stays listed while the condition persists."""
    return await _transition(
        db, item_id, current_user, action_items.acknowledge, "ACKNOWLEDGE_ACTION_ITEM"
    )


@router.post("/{item_id}/resolve")
async def resolve_action_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    return await _transition(db, item_id, current_user, action_items.resolve, "RESOLVE_ACTION_ITEM")


@router.post("/{item_id}/reopen")
async def reopen_action_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    """Return a resolved item to the open list without deleting its history."""
    item = await action_items.reopen(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Action item tidak ditemukan.")
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="REOPEN_ACTION_ITEM",
        target=f"ActionItem:{item.id}",
        details=f"{item.item_type}/{item.item_key} -> {item.status}",
    )
    await db.commit()
    return action_items.to_payload(item)
