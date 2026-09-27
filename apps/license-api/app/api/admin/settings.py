from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.config import settings
from app.models.models import AdminUser
from app.services import app_settings
from app.services.admin_service import create_audit_log

router = APIRouter()

MIN_GRACE_HOURS = 0
MAX_GRACE_HOURS = 24 * 30
MIN_TOLERANCE_SECONDS = 30
MAX_TOLERANCE_SECONDS = 3600
MIN_RATE_LIMIT = 1
MAX_RATE_LIMIT = 10_000

class SettingsSchema(BaseModel):
    grace_period_hours: int = Field(ge=MIN_GRACE_HOURS, le=MAX_GRACE_HOURS)
    global_kill_switch: bool
    timestamp_tolerance_seconds: int = Field(ge=MIN_TOLERANCE_SECONDS, le=MAX_TOLERANCE_SECONDS)
    rate_limit_per_minute: int = Field(ge=MIN_RATE_LIMIT, le=MAX_RATE_LIMIT)

@router.get("", response_model=SettingsSchema)
async def get_settings(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    return await _effective(db)

async def _effective(db: AsyncSession) -> SettingsSchema:
    """Environment values, overridden by anything persisted in the database."""
    return SettingsSchema(
        grace_period_hours=int(
            await app_settings.get_value(
                db, app_settings.KEY_GRACE_PERIOD_HOURS, settings.DEFAULT_GRACE_HOURS
            )
        ),
        global_kill_switch=bool(
            await app_settings.get_value(
                db, app_settings.KEY_KILL_SWITCH, settings.GLOBAL_KILL_SWITCH
            )
        ),
        timestamp_tolerance_seconds=int(
            await app_settings.get_value(
                db, app_settings.KEY_TIMESTAMP_TOLERANCE, settings.TIMESTAMP_TOLERANCE_SECONDS
            )
        ),
        rate_limit_per_minute=int(
            await app_settings.get_value(
                db, app_settings.KEY_RATE_LIMIT_PER_MINUTE, 30
            )
        ),
    )

@router.put("", response_model=SettingsSchema)
async def update_settings(
    req: SettingsSchema,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    """Persist platform settings.

    These used to mutate the in-process ``Settings`` object, so the kill switch
    -- the emergency stop for all trading -- reverted to its environment value on
    every restart and differed between workers. The dashboard showed "saved"
    either way. Writes now land in ``app_settings``; the environment only seeds
    the initial value.
    """
    await app_settings.set_values(
        db,
        {
            app_settings.KEY_GRACE_PERIOD_HOURS: req.grace_period_hours,
            app_settings.KEY_KILL_SWITCH: req.global_kill_switch,
            app_settings.KEY_TIMESTAMP_TOLERANCE: req.timestamp_tolerance_seconds,
            app_settings.KEY_RATE_LIMIT_PER_MINUTE: req.rate_limit_per_minute,
        },
    )

    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_SETTINGS",
        target="SYSTEM_CONFIG",
        details=f"grace={req.grace_period_hours}h, kill_switch={req.global_kill_switch}, tol={req.timestamp_tolerance_seconds}s, rate={req.rate_limit_per_minute}"
    )
    await db.commit()  # set_values already committed; persist the audit entry too

    return await _effective(db)

@router.post("/kill-switch", response_model=SettingsSchema)
async def set_kill_switch(
    enabled: bool,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    """One-tap emergency stop, separated from the full settings form.

    Deliberately its own endpoint so tripping the kill switch under incident
    pressure is a single call that cannot be blocked by an unrelated validation
    error in the rest of the payload.
    """
    await app_settings.set_values(db, {app_settings.KEY_KILL_SWITCH: enabled})
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="KILL_SWITCH_ON" if enabled else "KILL_SWITCH_OFF",
        target="SYSTEM_CONFIG",
        details=f"Emergency stop {'ENGAGED' if enabled else 'released'} by admin #{current_user.id}",
    )
    await db.commit()  # set_values already committed; persist the audit entry too
    return await _effective(db)


@router.post("/reset", response_model=SettingsSchema)
async def reset_settings(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    """Drop all database overrides and fall back to the environment values."""
    from sqlalchemy import delete

    from app.models.models import AppSetting

    try:
        await db.execute(delete(AppSetting))
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail="Gagal mereset konfigurasi.") from exc
    await db.commit()
    app_settings.invalidate_cache()

    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="RESET_SETTINGS",
        target="SYSTEM_CONFIG",
        details=f"Overrides removed, reverted to environment values by admin #{current_user.id}",
    )
    await db.commit()  # the delete already committed; persist the audit entry too
    return await _effective(db)
