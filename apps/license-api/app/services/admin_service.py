from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import AuditLog


async def create_audit_log(session: AsyncSession, admin_id: int, action: str, target: str, details: str):
    log = AuditLog(admin_id=admin_id, action=action, target=target, details=details)
    session.add(log)
    await session.commit()
