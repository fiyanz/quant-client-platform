
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.clock import utcnow
from app.core.security import generate_license_key
from app.models.models import AdminUser, License
from app.schemas.license import (
    LicenseCreate,
    LicenseRenew,
    LicenseResponse,
    LicenseUpdate,
)
from app.services.admin_service import create_audit_log
from app.services.license_service import calculate_expiry

router = APIRouter()

@router.get("", response_model=list[LicenseResponse])
async def list_licenses(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(License).order_by(License.id.desc()))
    return result.scalars().all()

@router.post("", response_model=LicenseResponse)
async def create_license(req: LicenseCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    starts_at = utcnow()

    expires_at = calculate_expiry(starts_at, req.duration_type, req.duration_value)
    
    lic = License(
        account_id=req.account_id,
        key=generate_license_key(),
        status="active",
        duration_type=req.duration_type,
        duration_value=req.duration_value,
        starts_at=starts_at,
        expires_at=expires_at
    )
    db.add(lic)
    await db.flush()  # assign the primary key without committing yet
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="CREATE_LICENSE",
        target=f"License:{lic.id}",
        details=f"Issued key {lic.key} to Account #{lic.account_id} for {lic.duration_value} {lic.duration_type}"
    )
    await db.commit()
    await db.refresh(lic)
    return lic

@router.get("/{id}", response_model=LicenseResponse)
async def get_license(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    return lic

@router.patch("/{id}", response_model=LicenseResponse)
async def patch_license(id: int, req: LicenseUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    if req.status is not None:
        lic.status = req.status
    lic.updated_at = utcnow()
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_LICENSE_STATUS",
        target=f"License:{lic.id}",
        details=f"Updated status of key {lic.key} to {lic.status}"
    )
    await db.commit()
    await db.refresh(lic)
    return lic

@router.post("/{id}/renew", response_model=LicenseResponse)
async def renew_license(id: int, req: LicenseRenew, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    
    now = utcnow()
    base_time = lic.expires_at if lic.expires_at and lic.expires_at > now else now
    lic.expires_at = calculate_expiry(base_time, req.duration_type, req.duration_value)
    lic.duration_type = req.duration_type
    lic.duration_value = req.duration_value
    lic.status = "active"
    lic.updated_at = now

    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="RENEW_LICENSE",
        target=f"License:{lic.id}",
        details=f"Renewed key {lic.key} for +{req.duration_value} {req.duration_type}"
    )
    await db.commit()
    await db.refresh(lic)
    return lic

@router.delete("/{id}")
async def delete_license(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    key = lic.key
    await db.delete(lic)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="DELETE_LICENSE",
        target=f"License:{id}",
        details=f"Deleted license key {key}"
    )
    await db.commit()
    return {"status": "success", "message": f"License {id} deleted"}
