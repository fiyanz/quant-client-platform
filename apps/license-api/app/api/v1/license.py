import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.client_ip import get_client_ip
from app.core.clock import to_epoch
from app.core.config import settings
from app.core.protocol import (
    MIN_NONCE_LENGTH,
    SIGNATURE_HEADER,
    compare_version,
    to_wire_status,
)
from app.core.security import (
    sign_response,
    validate_timestamp,
    verify_request_signature,
)
from app.models.models import Account, LicenseStatus
from app.schemas.license import ValidateRequest, ValidateResponse
from app.services import activations, app_settings, license_service
from app.services.nonce_store import claim_nonce

router = APIRouter()


@router.post("/validate", response_model=ValidateResponse)
async def validate_license(
    req: ValidateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_signature: str | None = Header(
        default=None,
        alias=SIGNATURE_HEADER,
        description="HMAC-SHA256 hex digest of the canonical request message",
    ),
):
    client_ip = get_client_ip(request)
    server_time = int(time.time())

    # Protocol v1: signature travels in the X-Signature header. The body field is
    # accepted as a fallback for clients that cannot set custom headers.
    signature = (x_signature or req.signature or "").strip()

    # 1. Global Kill Switch Check
    # Read once and reuse below, so the value the EA is told about is exactly
    # the one that was enforced.
    kill_switch_active = await license_service.get_kill_switch(db)
    if kill_switch_active:
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Kill switch aktif")
        raise HTTPException(status_code=503, detail="Service temporarily disabled (Kill switch)")

    # 2. Timestamp Validation
    if not validate_timestamp(req.timestamp):
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Timestamp tidak valid")
        raise HTTPException(status_code=401, detail="Invalid timestamp")

    # 3. Anti-replay: a nonce may be claimed only once per replay window
    if len(req.nonce) < MIN_NONCE_LENGTH:
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Nonce terlalu pendek")
        raise HTTPException(status_code=401, detail="Invalid nonce")
    if not claim_nonce(req.nonce, settings.NONCE_EXPIRY_SECONDS):
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Nonce dipakai ulang (replay)")
        raise HTTPException(status_code=401, detail="Invalid nonce")

    # 4. Check Account Registration
    account_obj = await db.scalar(
        select(Account).where(
            Account.account_number == req.account,
            Account.broker_server == req.server,
        )
    )
    if not account_obj:
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Akun tidak terdaftar")
        raise HTTPException(status_code=403, detail="License not found")

    # 5. Check License Existence
    license_obj = await license_service.find_by_account(db, req.account, req.server)
    if not license_obj:
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Lisensi tidak ditemukan")
        raise HTTPException(status_code=403, detail="License not found")

    # 6. Check Signature
    if not signature or not verify_request_signature(req.account, req.timestamp, req.nonce, req.server, req.company, req.ea_version, req.terminal_id, license_obj.key, signature):
        await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, "rejected", "Signature salah")
        raise HTTPException(status_code=401, detail="Invalid signature")

    # 7. Check License Expiration & Status
    lic_status, reason = license_service.check_status(license_obj)

    # 7b. Terminal activation limit (protocol v2)
    # Only for an otherwise-usable license: a suspended or expired key must not
    # burn its clients' slots while it is unusable, or unsuspending it would find
    # every terminal already registered. The signature is verified above, so by
    # here the caller demonstrably holds this license's key.
    if lic_status == LicenseStatus.ACTIVE:
        outcome = await activations.register(
            db, license_obj.id, req.terminal_id, req.ea_version
        )
        if not outcome.allowed:
            lic_status = "activation_limit"
            reason = f"Batas {outcome.limit} terminal sudah tercapai"

    # 8. Check EA Version Support
    min_version = await license_service.get_min_version(db)
    if lic_status == LicenseStatus.ACTIVE and not compare_version(req.ea_version, min_version):
        lic_status = "rejected"
        reason = "Versi terlalu lama"

    await license_service.log_validation(db, req.account, req.server, client_ip, req.ea_version, lic_status, reason)

    # Timestamps are stored naive-UTC; .timestamp() would read them as local time
    # and shift the expiry the EA receives by the server's UTC offset.
    expires_at = to_epoch(license_obj.expires_at)
    grace_hours = int(
        await app_settings.get_value(
            db, app_settings.KEY_GRACE_PERIOD_HOURS, settings.DEFAULT_GRACE_HOURS
        )
    )

    # The EA only understands the Protocol v1 vocabulary, so translate before both
    # signing and responding. The signature must cover the values actually sent.
    wire_status = to_wire_status(lic_status)

    return ValidateResponse(
        status=wire_status,
        expires_at=expires_at,
        grace_hours=grace_hours,
        nonce=req.nonce,
        server_time=server_time,
        signature=sign_response(wire_status, expires_at, grace_hours, req.nonce, server_time, license_obj.key),
        min_version=min_version,
        kill_switch=kill_switch_active,
    )
