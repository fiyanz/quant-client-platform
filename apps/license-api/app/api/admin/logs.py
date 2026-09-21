
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, ValidationLog

router = APIRouter()

@router.get("")
async def get_logs(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
    account: str | None = Query(None, description="Filter by account number"),
    result: str | None = Query(None, description="Filter by result status"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Page size")
):
    query = select(ValidationLog)
    count_query = select(func.count(ValidationLog.id))

    if account:
        query = query.where(ValidationLog.account_number == account)
        count_query = count_query.where(ValidationLog.account_number == account)
    if result:
        query = query.where(ValidationLog.result == result)
        count_query = count_query.where(ValidationLog.result == result)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(ValidationLog.id.desc()).offset((page - 1) * size).limit(size)
    items_result = await db.execute(query)
    items = items_result.scalars().all()

    return {
        "items": [
            {
                "id": log.id,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
                "account_number": log.account_number,
                "broker_server": log.broker_server,
                "client_ip": log.client_ip,
                "ea_version": log.ea_version,
                "result": log.result,
                "rejection_reason": log.rejection_reason,
            }
            for log in items
        ],
        "total": total,
        "page": page,
        "size": size,
    }
