
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_admin, get_db
from app.core.clock import utcnow
from app.core.security import generate_license_key
from app.models.models import Account, AdminUser, License
from app.schemas.license import (
    LicenseActivationsResponse,
    LicenseCreate,
    LicenseRenew,
    LicenseResponse,
    LicenseUpdate,
)
from app.services import activations
from app.services.admin_service import create_audit_log
from app.services.license_service import (
    LICENSE_FILTERS,
    apply_status_filter,
    calculate_expiry,
)
from app.services.license_service import counts_by_status as license_counts_by_status

router = APIRouter()

# Every response that serialises a License reads through account -> client. Left
# lazy, that raises MissingGreenlet inside the async request, so the load is
# stated in one place and reused.
_LICENSE_LOAD = selectinload(License.account).selectinload(Account.client)


async def _fetch_license(db: AsyncSession, license_id: int) -> License | None:
    """Re-read a license with its identity loaded, for any response that needs it."""
    return await db.scalar(select(License).options(_LICENSE_LOAD).where(License.id == license_id))

@router.get("", response_model=list[LicenseResponse])
async def list_licenses(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
    status: str | None = Query(
        None, description="all | active | expired | expiring | suspended | revoked"
    ),
):
    """Licenses, optionally narrowed to one status.

    ``status`` was already being sent by the admin UI and silently ignored here,
    so the whole list was shipped on every tab click and the browser filtered it
    with rules of its own. Both now use ``effective_status()``, which mirrors
    what the validator actually enforces rather than the stored column.
    """
    if status is None:
        status = "all"
    if status not in LICENSE_FILTERS:
        raise HTTPException(
            status_code=422,
            detail=f"status harus salah satu dari: {sorted(LICENSE_FILTERS)}",
        )
    stmt = apply_status_filter(
        select(License).options(_LICENSE_LOAD).order_by(License.id.desc()),
        status,
    )
    result = await db.execute(stmt)
    return result.scalars().all()


# Declared before /{id} so the literal path is not parsed as an int id.
@router.get("/counts")
async def license_counts(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
):
    """How many licenses fall in each bucket, for the tab badges.

    Derived from the same expression as the list filter, so a badge can never
    disagree with the rows under it. The UI used to compute these five numbers in
    the browser instead.
    """
    return await license_counts_by_status(db)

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
    return await _fetch_license(db, lic.id)

@router.get("/{id}", response_model=LicenseResponse)
async def get_license(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await _fetch_license(db, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    return lic

@router.patch("/{id}", response_model=LicenseResponse)
async def patch_license(id: int, req: LicenseUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    changes = []
    if req.status is not None:
        lic.status = req.status
        changes.append(f"status={req.status}")
    if req.max_activations is not None:
        # Lowering this below the number of terminals already registered does not
        # evict them -- it only refuses the next new one. Evicting silently would
        # stop a paying client's EA for a change they never asked for.
        lic.max_activations = req.max_activations
        changes.append(f"max_activations={req.max_activations}")
    lic.updated_at = utcnow()
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_LICENSE_STATUS" if req.status is not None else "UPDATE_LICENSE_LIMIT",
        target=f"License:{lic.id}",
        details=f"Updated key {lic.key}: {', '.join(changes) or 'no change'}"
    )
    await db.commit()
    return await _fetch_license(db, lic.id)

async def _activation_payload(db: AsyncSession, lic: License) -> dict:
    rows = await activations.list_for_license(db, lic.id)
    return {
        "license_id": lic.id,
        "max_activations": lic.max_activations,
        "used": len(rows),
        "activations": rows,
    }

@router.get("/{id}/activations", response_model=LicenseActivationsResponse)
async def list_activations(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    """Terminals this license is in use from, and how the limit stands."""
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    return await _activation_payload(db, lic)

@router.delete("/{id}/activations/{activation_id}", response_model=LicenseActivationsResponse)
async def release_activation(id: int, activation_id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    """Free one terminal's slot.

    Needed whenever a client legitimately gets a new ``terminal_id``: reinstalling
    Windows, changing the Windows username, or moving to another VPS all change the
    data-folder path the id is derived from, and without this they would be locked
    out of their own EA for good.
    """
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    key_prefix = lic.key
    terminal_id = await activations.release(db, lic.id, activation_id)
    if terminal_id is None:
        raise HTTPException(status_code=404, detail="Activation not found for this license")
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="RELEASE_TERMINAL",
        target=f"License:{lic.id}",
        details=f"Freed a slot for terminal {terminal_id[:12]}… on key {key_prefix}",
    )
    await db.commit()
    return await _activation_payload(db, await db.get(License, id))

@router.delete("/{id}/activations", response_model=LicenseActivationsResponse)
async def release_all_activations(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    """Free every terminal slot. For a blanket reset, e.g. handing a key to a new owner."""
    lic = await db.get(License, id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    released = await activations.release_all(db, lic.id)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="RELEASE_ALL_TERMINALS",
        target=f"License:{lic.id}",
        details=f"Freed {released} terminal slot(s) on key {lic.key}",
    )
    await db.commit()
    return await _activation_payload(db, await db.get(License, id))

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
    return await _fetch_license(db, lic.id)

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
