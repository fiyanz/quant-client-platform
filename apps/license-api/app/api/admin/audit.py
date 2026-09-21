from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, AuditLog

router = APIRouter()

@router.get("")
async def get_audit_logs(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
    action: str | None = Query(None, description="Filter by action type"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Page size")
):
    query = (
        select(AuditLog, AdminUser.username.label("admin_username"))
        .outerjoin(AdminUser, AuditLog.admin_id == AdminUser.id)
    )
    count_query = select(func.count(AuditLog.id))

    if action:
        query = query.where(AuditLog.action == action)
        count_query = count_query.where(AuditLog.action == action)

    total_res = await db.execute(count_query)
    total = total_res.scalar_one()

    query = query.order_by(desc(AuditLog.id)).offset((page - 1) * size).limit(size)
    items_res = await db.execute(query)
    rows = items_res.all()

    return {
        "items": [
            {
                "id": log.id,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
                "admin_id": log.admin_id,
                "admin_username": admin_username or f"Admin #{log.admin_id}",
                "action": log.action,
                "target": log.target,
                "details": log.details,
            }
            for log, admin_username in rows
        ],
        "total": total,
        "page": page,
        "size": size,
    }
