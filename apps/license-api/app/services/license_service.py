
import logging
from datetime import datetime

from dateutil.relativedelta import relativedelta
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.config import settings
from app.core.protocol import DEFAULT_MIN_EA_VERSION, parse_version
from app.models.models import (
    Account,
    DurationType,
    License,
    LicenseStatus,
    Release,
    ValidationLog,
)
from app.services import app_settings

logger = logging.getLogger("license-api.license")


async def find_by_account(session: AsyncSession, account_number: str, broker_server: str) -> License | None:
    """Return the license that should govern this account right now.

    An account can hold several licenses (the admin API allows re-issuing one),
    so "newest by created_at" is not always correct: a freshly issued but
    already-expired license would shadow an older still-valid one and lock the
    client out. Prefer a currently-usable license, and only fall back to the
    newest so that error reporting still reflects something real.
    """
    stmt = (
        select(License)
        .join(Account, License.account_id == Account.id)
        .where(
            Account.account_number == account_number,
            Account.broker_server == broker_server,
        )
        .order_by(desc(License.created_at))
    )
    result = await session.execute(stmt)
    candidates = result.scalars().all()
    if not candidates:
        return None
    for candidate in candidates:
        status, _ = check_status(candidate)
        if status == LicenseStatus.ACTIVE:
            return candidate
    return candidates[0]

def check_status(license: License, now: datetime | None = None) -> tuple[str, str | None]:
    """Resolve a license to an internal status. ``starts_at`` is honoured.

    ``starts_at`` used to be ignored, so a license dated in the future was
    reported active and the EA would trade outside the licensed window.
    """
    now = now or utcnow()
    if license.status == LicenseStatus.SUSPENDED:
        return LicenseStatus.SUSPENDED, "Lisensi ditangguhkan"
    if license.status == LicenseStatus.REVOKED:
        return LicenseStatus.REVOKED, "Lisensi dicabut"
    if license.status != LicenseStatus.ACTIVE:
        return license.status, f"Status: {license.status}"
    if license.starts_at and license.starts_at > now:
        return LicenseStatus.NOT_STARTED, "Lisensi belum mulai berlaku"
    if license.expires_at < now:
        return LicenseStatus.EXPIRED, "Expired"
    return LicenseStatus.ACTIVE, None

async def log_validation(session: AsyncSession, account_number: str, broker_server: str, client_ip: str, ea_version: str, result: str, reason: str | None = None):
    log = ValidationLog(
        account_number=account_number,
        broker_server=broker_server,
        client_ip=client_ip,
        ea_version=ea_version,
        result=result,
        rejection_reason=reason
    )
    session.add(log)
    await session.commit()

async def get_min_version(session: AsyncSession) -> str:
    """Lowest EA version still allowed platform-wide.

    A stored ``min_supported`` that cannot be parsed is **ignored** (and logged
    loudly) rather than enforced. compare_version() fails closed for a
    *client* that reports a broken version, which is the right call -- but
    applying that same rule to a corrupt operator-entered minimum would lock
    out every EA on every platform while the admin reads "your EA is outdated".
    Broken data should not be able to stop trading; it should be visible.
    """
    stmt = select(Release.min_supported).where(Release.revoked == False).order_by(desc(Release.created_at))
    result = await session.execute(stmt)
    raw = result.scalars().first()

    if raw is None:
        return DEFAULT_MIN_EA_VERSION
    if parse_version(raw) is None:
        logger.warning(
            "Ignoring unparseable Release.min_supported %r: it would otherwise block "
            "every EA. Fix the release row in the dashboard (use a format like '3.20').",
            raw,
        )
        return DEFAULT_MIN_EA_VERSION
    return raw

async def get_kill_switch(session: AsyncSession) -> bool:
    """Platform-wide emergency stop.

    Read from the database (seeded from ``GLOBAL_KILL_SWITCH``) so the switch
    survives a restart -- it used to be an in-memory mutation of the Settings
    object, meaning a deploy silently re-enabled trading.
    """
    override = await app_settings.get_value(
        session, app_settings.KEY_KILL_SWITCH, settings.GLOBAL_KILL_SWITCH
    )
    return bool(override)

def calculate_expiry(starts_at: datetime, duration_type: str, duration_value: int) -> datetime:
    """Extend ``starts_at`` by the requested duration.

    Unknown duration types used to fall through to ``return starts_at``, which
    issued a license that was already expired on creation with no error anywhere.
    The request schemas now constrain the value, and this raises rather than
    producing a silently broken license if anything slips past them.
    """
    if duration_value < 1:
        raise ValueError("duration_value must be at least 1")
    if duration_type == DurationType.DAILY:
        return starts_at + relativedelta(days=duration_value)
    if duration_type == DurationType.MONTHLY:
        return starts_at + relativedelta(months=duration_value)
    if duration_type == DurationType.YEARLY:
        return starts_at + relativedelta(years=duration_value)
    raise ValueError(f"unknown duration_type: {duration_type!r}")
