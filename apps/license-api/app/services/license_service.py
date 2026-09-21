from datetime import datetime

from dateutil.relativedelta import relativedelta
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import (
    Account,
    DurationType,
    License,
    LicenseStatus,
    Release,
    ValidationLog,
)


async def find_by_account(session: AsyncSession, account_number: str, broker_server: str) -> License | None:
    stmt = select(License).join(Account).where(
        Account.account_number == account_number,
        Account.broker_server == broker_server
    ).order_by(desc(License.created_at))
    result = await session.execute(stmt)
    return result.scalars().first()

def check_status(license: License) -> tuple[str, str | None]:
    if license.status == LicenseStatus.SUSPENDED:
        return license.status, "Lisensi ditangguhkan"
    if license.status == LicenseStatus.REVOKED:
        return license.status, "Lisensi dicabut"
    if license.status != LicenseStatus.ACTIVE:
        return license.status, f"Status: {license.status}"
    if license.expires_at < datetime.utcnow():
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
    stmt = select(Release.min_supported).where(Release.revoked == False).order_by(desc(Release.created_at))
    result = await session.execute(stmt)
    return result.scalars().first() or "1.0.0"

def get_kill_switch() -> bool:
    return settings.GLOBAL_KILL_SWITCH

def calculate_expiry(starts_at: datetime, duration_type: str, duration_value: int) -> datetime:
    if duration_type == DurationType.DAILY:
        return starts_at + relativedelta(days=duration_value)
    elif duration_type == DurationType.MONTHLY:
        return starts_at + relativedelta(months=duration_value)
    elif duration_type == DurationType.YEARLY:
        return starts_at + relativedelta(years=duration_value)
    return starts_at
