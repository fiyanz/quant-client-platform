"""Storage and retrieval for copy-trade signals.

Two operations, and both have a failure mode that costs a client money, so the
constraints live in the database rather than in these functions alone.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.config import settings
from app.models.models import CopySignal

logger = logging.getLogger("license-api.copier")

# How long a signal stays available for a slave that was offline. Long enough to
# survive a restart or a network blip, short enough that a slave coming back after
# a day does not replay stale entries into the market.
SIGNAL_RETENTION_MINUTES = 30

# A slave asks for everything after row N. If it has been away longer than the
# retention window, the rows it wants are gone, and the honest answer is "start
# from now" rather than to silently hand it a gap.
MAX_SIGNALS_PER_POLL = 100


def _from_epoch(epoch: int) -> datetime:
    """Naive UTC, matching every other timestamp column in this schema.

    The inverse of ``core.clock.to_epoch``. Going the other way must not use
    ``datetime.fromtimestamp`` on its own: that yields a local-time value, so a
    master on a WIB machine would have its signals stored seven hours off and
    every one of them judged stale on arrival.
    """
    return datetime.fromtimestamp(epoch, UTC).replace(tzinfo=None)


async def publish(session: AsyncSession, account_id: int, payload) -> bool:
    """Store one signal. Returns False when the key was already present.

    Uniqueness is enforced by a constraint, so this catches the IntegrityError
    rather than pre-checking with a SELECT: two concurrent publishes of the same
    key would both pass a pre-check and then collide on insert.
    """
    signal = CopySignal(
        signal_key=payload.signal_key,
        account_id=account_id,
        action=payload.action,
        symbol=payload.symbol,
        magic=payload.magic,
        volume=payload.volume,
        sl=payload.sl,
        tp=payload.tp,
        comment=payload.comment,
        sent_at=_from_epoch(payload.sent_at),
        received_at=utcnow(),
    )
    session.add(signal)
    try:
        await session.commit()
    except IntegrityError:
        # Already stored. A master retrying after a timeout lands here, and the
        # signal it wanted stored is stored, so this is success, not a conflict.
        await session.rollback()
        return False
    return True


async def fetch_since(
    session: AsyncSession,
    account_id: int,
    since_id: int,
    allow_open: bool = True,
) -> list[CopySignal]:
    """Signals for one master that the caller has not seen yet, oldest first.

    Oldest first on purpose: the slave applies them in the order the master made
    them, so a close arriving after an open closes the right position.

    ``allow_open=False`` withholds new entries while still delivering closes and
    modifications. A client whose licence just lapsed must be able to get out of
    the market; cutting them off entirely would strand open positions they can no
    longer manage, which is a worse outcome than letting them flatten.
    """
    stmt = select(CopySignal).where(
        CopySignal.account_id == account_id, CopySignal.id > since_id
    )
    if not allow_open:
        stmt = stmt.where(CopySignal.action != "open")
    stmt = stmt.order_by(CopySignal.id).limit(MAX_SIGNALS_PER_POLL)
    return list((await session.scalars(stmt)).all())


async def prune(session: AsyncSession) -> int:
    """Drop signals past the retention window. Returns how many went."""
    cutoff = utcnow() - timedelta(minutes=settings.COPIER_RETENTION_MINUTES)
    result = await session.execute(delete(CopySignal).where(CopySignal.received_at < cutoff))
    await session.commit()
    removed = result.rowcount or 0
    if removed:
        logger.info(
            "copier: pruned %d signal(s) older than %d minutes",
            removed,
            settings.COPIER_RETENTION_MINUTES,
        )
    return removed
