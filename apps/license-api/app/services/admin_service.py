from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import AuditLog


async def create_audit_log(session: AsyncSession, admin_id: int, action: str, target: str, details: str) -> None:
    """Stage an audit entry inside the caller's transaction.

    This used to ``commit()``, which silently committed whatever unrelated work
    the caller had pending -- in ``POST /admin/clients/onboard`` that meant the
    audit log committed the client, account and license *before* the caller's own
    ``IntegrityError`` handler could run, so a duplicate account surfaced as a 500
    instead of a 409. Flushing only keeps the entry staged so the caller's commit
    is the single atomic boundary.
    """
    log = AuditLog(admin_id=admin_id, action=action, target=target, details=details)
    session.add(log)
    await session.flush()
