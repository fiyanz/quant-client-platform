"""Detection and lifecycle management for the dashboard's action items.

Detection reuses the same conditions the dashboard already computed, but the
results are now *persisted* rather than re-derived per request:

* re-detecting a condition bumps ``occurrence_count`` / ``last_seen_at``
  instead of creating a duplicate row;
* when a condition stops holding, the item moves to ``resolved`` -- it is never
  deleted -- so the operator can still see what happened and who handled it;
* ``acknowledged`` is a deliberate "I have seen this" marker that survives the
  condition recurring.
"""

import json
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.models import (
    ActionItem,
    ActionItemSeverity,
    ActionItemStatus,
)

logger = logging.getLogger("license-api.action-items")

# Resolved items older than this stop appearing in the "recently resolved" strip.
# The rows themselves are always retained.
RESOLVED_VISIBLE_DAYS = 7


class Detected:
    """One condition that currently holds, ready to be materialised."""

    __slots__ = ("detail", "item_key", "item_type", "severity", "title")

    def __init__(
        self,
        item_type: str,
        item_key: str,
        title: str,
        detail: dict,
        severity: str = ActionItemSeverity.WARNING,
    ):
        self.item_type = item_type
        self.item_key = item_key
        self.severity = severity
        self.title = title
        self.detail = detail


async def sync(session: AsyncSession, detected: list[Detected]) -> dict[str, int]:
    """Reconcile stored action items with the conditions that currently hold."""
    now = utcnow()
    seen_keys: set[tuple[str, str]] = set()
    opened = refreshed = 0

    for item in detected:
        key = (item.item_type, item.item_key)
        seen_keys.add(key)
        existing = await session.scalar(
            select(ActionItem).where(
                ActionItem.item_type == item.item_type,
                ActionItem.item_key == item.item_key,
            )
        )

        if existing is None:
            session.add(
                ActionItem(
                    item_type=item.item_type,
                    item_key=item.item_key,
                    severity=item.severity,
                    title=item.title,
                    detail=json.dumps(item.detail, default=str),
                    status=ActionItemStatus.OPEN,
                    occurrence_count=1,
                    first_seen_at=now,
                    last_seen_at=now,
                )
            )
            opened += 1
            continue

        existing.last_seen_at = now
        existing.severity = item.severity
        existing.title = item.title
        existing.detail = json.dumps(item.detail, default=str)
        existing.occurrence_count += 1

        # A resolved row stays resolved. The operator closed it deliberately, and
        # reopening on the next detection made the dashboard unusable for any
        # condition that persists -- an account on two IPs, say, where clicking
        # "done" was undone seconds later by the next sync. The counters above
        # still advance, so the history shows the problem kept occurring after it
        # was handled, which is the fact the operator actually needs.
        refreshed += 1

    await session.flush()

    # Anything still open/acknowledged but no longer detected is now resolved.
    auto_resolved = 0
    still_pending = (
        await session.scalars(select(ActionItem).where(ActionItem.status != ActionItemStatus.RESOLVED))
    ).all()
    for item in still_pending:
        if (item.item_type, item.item_key) in seen_keys:
            continue
        item.status = ActionItemStatus.RESOLVED
        item.resolved_at = now
        item.resolved_by = None
        auto_resolved += 1
        logger.info(
            "Action item %s/%s no longer detected; auto-resolved", item.item_type, item.item_key
        )

    await session.commit()
    return {"opened": opened, "refreshed": refreshed, "auto_resolved": auto_resolved}


async def acknowledge(session: AsyncSession, item_id: int, admin_id: int) -> ActionItem | None:
    """Mark as seen. Stays put even if the condition recurs."""
    item = await session.get(ActionItem, item_id)
    if item is None:
        return None
    if item.status != ActionItemStatus.ACKNOWLEDGED:
        item.status = ActionItemStatus.ACKNOWLEDGED
        item.acknowledged_at = utcnow()
        item.acknowledged_by = admin_id
        await session.commit()
    return item


async def resolve(session: AsyncSession, item_id: int, admin_id: int) -> ActionItem | None:
    item = await session.get(ActionItem, item_id)
    if item is None:
        return None
    if item.status != ActionItemStatus.RESOLVED:
        item.status = ActionItemStatus.RESOLVED
        item.resolved_at = utcnow()
        item.resolved_by = admin_id
        await session.commit()
    return item


async def reopen(session: AsyncSession, item_id: int) -> ActionItem | None:
    item = await session.get(ActionItem, item_id)
    if item is None:
        return None
    if item.status != ActionItemStatus.OPEN:
        item.status = ActionItemStatus.OPEN
        item.resolved_at = None
        item.resolved_by = None
        await session.commit()
    return item


async def list_items(
    session: AsyncSession,
    status_filter: str = "open",
    include_resolved_within_days: int = RESOLVED_VISIBLE_DAYS,
) -> list[ActionItem]:
    """Items for the panel.

    ``open`` and ``acknowledged`` come back in full. ``resolved`` is limited to a
    recent window so the "recently handled" strip cannot grow forever, while the
    rows themselves are retained for audit.
    """
    if status_filter == "all":
        stmt = select(ActionItem)
    elif status_filter == ActionItemStatus.RESOLVED:
        cutoff = utcnow() - timedelta(days=include_resolved_within_days)
        stmt = select(ActionItem).where(
            ActionItem.status == ActionItemStatus.RESOLVED,
            ActionItem.resolved_at.is_not(None),
            ActionItem.resolved_at >= cutoff,
        )
    else:
        stmt = select(ActionItem).where(ActionItem.status == status_filter)

    stmt = stmt.order_by(ActionItem.last_seen_at.desc(), ActionItem.id.desc())
    return list((await session.scalars(stmt)).all())


def to_payload(item: ActionItem) -> dict:
    try:
        detail = json.loads(item.detail or "{}")
    except json.JSONDecodeError:
        detail = {}
    return {
        "id": item.id,
        "item_type": item.item_type,
        "item_key": item.item_key,
        "severity": item.severity,
        "title": item.title,
        "detail": detail,
        "status": item.status,
        "occurrence_count": item.occurrence_count,
        "first_seen_at": item.first_seen_at.isoformat() if item.first_seen_at else None,
        "last_seen_at": item.last_seen_at.isoformat() if item.last_seen_at else None,
        "acknowledged_at": item.acknowledged_at.isoformat() if item.acknowledged_at else None,
        "acknowledged_by": item.acknowledged_by,
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "resolved_by": item.resolved_by,
    }


async def counts_by_status(session: AsyncSession) -> dict[str, int]:
    """Open / acknowledged / recently-resolved counts, for the badge."""
    cutoff = utcnow() - timedelta(days=RESOLVED_VISIBLE_DAYS)
    items = (
        await session.scalars(
            select(ActionItem).where(
                # Everything still pending, plus resolved items recent enough to
                # show. Resolved-but-ancient rows must not inflate the badge.
                (ActionItem.status != ActionItemStatus.RESOLVED)
                | (
                    (ActionItem.status == ActionItemStatus.RESOLVED)
                    & ActionItem.resolved_at.is_not(None)
                    & (ActionItem.resolved_at >= cutoff)
                )
            )
        )
    ).all()
    out = {"open": 0, "acknowledged": 0, "resolved": 0}
    for item in items:
        if item.status in out:
            out[item.status] += 1
    return out
