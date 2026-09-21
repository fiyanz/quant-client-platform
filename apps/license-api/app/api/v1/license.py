import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import (
    sign_response,
    validate_timestamp,
    verify_request_signature,
)
from app.schemas.license import ValidateRequest, ValidateResponse
from app.services import license_service

router = APIRouter()

def compare_version(v1, v2):
    # simplistic version comparison
    try:
        p1 = [int(x) for x in v1.split('.')]
        p2 = [int(x) for x in v2.split('.')]
        return p1 >= p2
    except (ValueError, AttributeError):
        return True



@router.post("/validate", response_model=ValidateResponse)
async def validate_license(req: ValidateRequest, request: Request, db: AsyncSession = Depends(get_db)):
    client_ip = request.client.host
    server_time = int(time.time())

    if not validate_timestamp(req.timestamp):
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Invalid timestamp")
        raise HTTPException(status_code=401, detail="Invalid timestamp")

    license_obj = await license_service.find_by_account(db, req.account, req.server)
    if not license_obj:
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "License not found")
        raise HTTPException(status_code=403, detail="License not found")

    if not verify_request_signature(req.account, req.timestamp, req.nonce, req.server, req.company, req.ea_version, license_obj.key, req.signature):
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Invalid signature")
        raise HTTPException(status_code=401, detail="Invalid signature")

    lic_status, reason = license_service.check_status(license_obj)
    
    if lic_status == "active":
        min_version = await license_service.get_min_version(db)
        if not compare_version(req.ea_version, min_version):
            lic_status = "rejected"
            reason = "Unsupported EA version"

    await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, lic_status, reason)

    expires_at = int(license_obj.expires_at.timestamp())
    grace_hours = settings.DEFAULT_GRACE_HOURS

    signature = sign_response(lic_status, expires_at, grace_hours, req.nonce, server_time, license_obj.key)

    return ValidateResponse(
        status=lic_status,
        expires_at=expires_at,
        grace_hours=grace_hours,
        nonce=req.nonce,
        server_time=server_time,
        signature=signature,
        min_version=await license_service.get_min_version(db),
        kill_switch=license_service.get_kill_switch()
    )
