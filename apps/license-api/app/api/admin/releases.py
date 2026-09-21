from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, Release
from app.schemas.release import ReleaseCreate, ReleaseResponse, ReleaseUpdate
from app.services.admin_service import create_audit_log

router = APIRouter()

@router.get("", response_model=list[ReleaseResponse])
async def list_releases(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Release).order_by(Release.id.desc()))
    return result.scalars().all()

@router.post("", response_model=ReleaseResponse)
async def create_release(req: ReleaseCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    rel = Release(
        version=req.version,
        min_supported=req.min_supported,
        sha256_hash=req.sha256_hash,
        revoked=False
    )
    db.add(rel)
    await db.commit()
    await db.refresh(rel)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="PUBLISH_RELEASE",
        target=f"Release:{rel.id}",
        details=f"Published version {rel.version} (min_supported: {rel.min_supported})"
    )
    return rel

@router.get("/{id}", response_model=ReleaseResponse)
async def get_release(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    rel = await db.get(Release, id)
    if not rel:
        raise HTTPException(status_code=404, detail="Release not found")
    return rel

@router.patch("/{id}", response_model=ReleaseResponse)
async def patch_release(id: int, req: ReleaseUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    rel = await db.get(Release, id)
    if not rel:
        raise HTTPException(status_code=404, detail="Release not found")
    if req.revoked is not None:
        rel.revoked = req.revoked
    await db.commit()
    await db.refresh(rel)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="REVOKE_RELEASE" if req.revoked else "UNREVOKE_RELEASE",
        target=f"Release:{rel.id}",
        details=f"Release {rel.version} revoked status changed to {req.revoked}"
    )
    return rel

@router.delete("/{id}")
async def delete_release(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    rel = await db.get(Release, id)
    if not rel:
        raise HTTPException(status_code=404, detail="Release not found")
    ver = rel.version
    await db.delete(rel)
    await db.commit()
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="DELETE_RELEASE",
        target=f"Release:{id}",
        details=f"Deleted release {ver}"
    )
    return {"status": "success", "message": f"Release {id} deleted"}
