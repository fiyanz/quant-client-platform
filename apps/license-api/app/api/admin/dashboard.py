from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import Account, AdminUser, Client, License, ValidationLog

router = APIRouter()

@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    # 1. Active Licenses
    active_lic_res = await db.execute(
        select(func.count(License.id)).where(License.status == "active")
    )
    active_licenses = active_lic_res.scalar_one()

    # 2. Total Clients
    clients_res = await db.execute(select(func.count(Client.id)))
    total_clients = clients_res.scalar_one()

    # 3. Validations in last 24 hours
    since_yesterday = datetime.utcnow() - timedelta(hours=24)

    val_today_res = await db.execute(
        select(func.count(ValidationLog.id)).where(ValidationLog.timestamp >= since_yesterday)
    )
    validations_today = val_today_res.scalar_one()

    # 4. Pending IB Verifications
    pending_res = await db.execute(
        select(func.count(Account.id)).where(Account.ib_verified.is_(False))
    )
    pending_verifications = pending_res.scalar_one()

    # 5. Recent 10 Validations
    recent_logs_res = await db.execute(
        select(ValidationLog).order_by(ValidationLog.id.desc()).limit(10)
    )
    recent_logs = recent_logs_res.scalars().all()

    recent_validations = [
        {
            "id": log.id,
            "account": log.account_number,
            "status": log.result,
            "ip": log.client_ip,
            "time": log.timestamp.isoformat() if log.timestamp else None,
            "reason": log.rejection_reason,
        }
        for log in recent_logs
    ]

    return {
        # CamelCase for React frontend
        "activeLicenses": active_licenses,
        "totalClients": total_clients,
        "validationsToday": validations_today,
        "pendingVerifications": pending_verifications,
        "recentValidations": recent_validations,
        # snake_case aliases
        "active_licenses": active_licenses,
        "total_clients": total_clients,
        "validations_today": validations_today,
        "pending_verifications": pending_verifications,
    }
