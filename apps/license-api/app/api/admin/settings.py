from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.config import settings
from app.models.models import AdminUser
from app.services.admin_service import create_audit_log

router = APIRouter()

class SettingsSchema(BaseModel):
    grace_period_hours: int
    global_kill_switch: bool
    timestamp_tolerance_seconds: int
    rate_limit_per_minute: int = 30

@router.get("", response_model=SettingsSchema)
async def get_settings(current_user: AdminUser = Depends(get_current_admin)):
    return SettingsSchema(
        grace_period_hours=settings.DEFAULT_GRACE_HOURS,
        global_kill_switch=settings.GLOBAL_KILL_SWITCH,
        timestamp_tolerance_seconds=settings.TIMESTAMP_TOLERANCE_SECONDS,
        rate_limit_per_minute=30,
    )

@router.put("", response_model=SettingsSchema)
async def update_settings(
    req: SettingsSchema,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    settings.DEFAULT_GRACE_HOURS = req.grace_period_hours
    settings.GLOBAL_KILL_SWITCH = req.global_kill_switch
    settings.TIMESTAMP_TOLERANCE_SECONDS = req.timestamp_tolerance_seconds

    # Log to audit
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_SETTINGS",
        target="SYSTEM_CONFIG",
        details=f"grace={req.grace_period_hours}h, kill_switch={req.global_kill_switch}, tol={req.timestamp_tolerance_seconds}s, rate={req.rate_limit_per_minute}"
    )

    return req
