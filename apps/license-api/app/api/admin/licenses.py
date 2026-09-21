from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.security import generate_license_key
from app.models.models import AdminUser, License
from app.schemas.license import LicenseCreate, LicenseResponse
from app.services.license_service import calculate_expiry

router = APIRouter()

@router.get("", response_model=list[LicenseResponse])
async def list_licenses(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(License))
    return result.scalars().all()

@router.post("", response_model=LicenseResponse)
async def create_license(req: LicenseCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    starts_at = datetime.utcnow()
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
    await db.commit()
    await db.refresh(lic)
    return lic

@router.patch("/{id}")
async def patch_license(id: int): pass

@router.post("/{id}/renew")
async def renew_license(id: int): pass
