"""Terminal activation tracking -- what makes ``licenses.max_activations`` real.

Both the column and the admin UI label ("Max Terminals: 1") existed long before
anything read them: a license could be used from any number of terminals and the
number was decorative. Each installation now occupies one slot per license.

What this does and does not buy, stated plainly:

* It stops an EA from being copied to several machines by accident, which is by
  far the common case, and it makes deliberate sharing visible in the admin UI.
* It does **not** stop a client who holds the license key from signing a
  different ``terminal_id`` on purpose. ``terminal_id`` is only as trustworthy as
  the HMAC over it, and they have the key. This is a licensing control, not a
  cryptographic lock; binding a device unforgeably needs a different design.
"""

import logging
from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.models import License, LicenseActivation

logger = logging.getLogger("license-api.activations")


class Outcome(NamedTuple):
    """Result of registering a terminal against a license."""

    allowed: bool
    used: int
    limit: int
    already_active: bool


def platform_from_ea_version(ea_version: str) -> str:
    """MT5 builds tag themselves ``3.20-mt5``; everything else is treated as MT4."""
    return "mt5" if "mt5" in str(ea_version).lower() else "mt4"


async def _count_for(session: AsyncSession, license_id: int) -> int:
    result = await session.execute(
        select(func.count(LicenseActivation.id)).where(
            LicenseActivation.license_id == license_id
        )
    )
    return result.scalar_one()


async def register(
    session: AsyncSession, license_id: int, terminal_id: str, ea_version: str
) -> Outcome:
    """Claim a slot for ``terminal_id``, or report that the license is full.

    Returns ``allowed=False`` without raising: the caller decides how to report
    it, and the platform already has a wire status for it.
    """
    now = utcnow()
    platform = platform_from_ea_version(ea_version)

    # Serialise registrations for this license. The unique constraint only guards
    # the *same* terminal twice; two *different* new terminals would both read
    # "used = 0" and both insert, leaving a license with more slots than it is
    # allowed. Locking the license row closes that window.
    license_row = await session.scalar(
        select(License).where(License.id == license_id).with_for_update()
    )
    if license_row is None:
        return Outcome(False, 0, 0, False)
    limit = license_row.max_activations

    existing = await session.scalar(
        select(LicenseActivation).where(
            LicenseActivation.license_id == license_id,
            LicenseActivation.terminal_id == terminal_id,
        )
    )
    if existing is not None:
        # The common case: the same terminal validating again. Never consumes a
        # second slot, so a plain restart or VPS reboot is invisible to the limit.
        existing.last_seen_at = now
        existing.platform = platform
        await session.commit()
        return Outcome(True, await _count_for(session, license_id), limit, True)

    used = await _count_for(session, license_id)
    if used >= limit:
        logger.info(
            "License %s refused a new terminal: %d/%d slots in use",
            license_id,
            used,
            limit,
        )
        return Outcome(False, used, limit, False)

    session.add(
        LicenseActivation(
            license_id=license_id,
            terminal_id=terminal_id,
            platform=platform,
            first_seen_at=now,
            last_seen_at=now,
        )
    )
    try:
        await session.commit()
    except IntegrityError:
        # Another request registered this exact terminal first. That is the
        # outcome we wanted, so treat it as already active rather than an error.
        await session.rollback()
        return Outcome(True, await _count_for(session, license_id), limit, True)
    return Outcome(True, used + 1, limit, False)


async def list_for_license(session: AsyncSession, license_id: int) -> list[LicenseActivation]:
    result = await session.scalars(
        select(LicenseActivation)
        .where(LicenseActivation.license_id == license_id)
        .order_by(LicenseActivation.last_seen_at.desc())
    )
    return list(result.all())


async def release(session: AsyncSession, license_id: int, activation_id: int) -> str | None:
    """Free one terminal's slot. Returns the released ``terminal_id``, or None.

    This is the escape hatch for a client who reinstalled Windows or changed
    username: their ``terminal_id`` is derived from the data-folder path, so it
    legitimately changes and would otherwise lock them out of their own EA.

    Returns a plain string rather than the ORM row on purpose -- the row is
    deleted and committed here, so handing the caller a detached instance would
    make every attribute access on it fail.
    """
    row = await session.get(LicenseActivation, activation_id)
    if row is None or row.license_id != license_id:
        return None
    terminal_id = row.terminal_id
    await session.delete(row)
    await session.commit()
    return terminal_id


async def release_all(session: AsyncSession, license_id: int) -> int:
    rows = await list_for_license(session, license_id)
    for row in rows:
        await session.delete(row)
    await session.commit()
    return len(rows)
