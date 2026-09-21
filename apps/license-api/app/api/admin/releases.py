from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, Release
from app.schemas.release import ReleaseCreate, ReleaseResponse

router = APIRouter()

@router.get("", response_model=list[ReleaseResponse])
async def list_releases(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Release))
    return result.scalars().all()

@router.post("", response_model=ReleaseResponse)
async def create_release(req: ReleaseCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    rel = Release(version=req.version, min_supported=req.min_supported, sha256_hash=req.sha256_hash)
    db.add(rel)
    await db.commit()
    await db.refresh(rel)
    return rel

@router.patch("/{id}")
async def patch_release(id: int): pass
