from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db, oauth2_scheme
from app.core.client_ip import get_client_ip
from app.core.config import settings
from app.core.security import (
    burn_password_comparison,
    create_admin_token,
    hash_password,
    revoke_admin_token,
    verify_password,
)
from app.models.models import AdminUser
from app.schemas.admin import AdminCreate, AdminLogin, AdminToken, LogoutResponse
from app.services import login_throttle
from app.services.admin_service import create_audit_log

router = APIRouter()

@router.post("/register", response_model=AdminToken)
async def register(req: AdminCreate, db: AsyncSession = Depends(get_db)):
    """Bootstrap the very first admin account.

    Disabled unless ALLOW_ADMIN_REGISTER=true. An always-open registration
    route means whoever reaches it first owns the platform, so the intended
    flow is `scripts/seed_admin.py`, and this endpoint stays off in production.
    Returns 404 (not 403) while disabled so the route is not advertised.
    """
    if not settings.ALLOW_ADMIN_REGISTER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    username = req.username.strip()
    if not username:
        raise HTTPException(status_code=400, detail="Username tidak boleh kosong.")

    existing = await db.scalar(select(func.count()).select_from(AdminUser))
    if existing:
        raise HTTPException(status_code=400, detail="Admin already exists")

    user = AdminUser(username=username, password_hash=hash_password(req.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        # Lost a race against a concurrent bootstrap request.
        await db.rollback()
        raise HTTPException(status_code=400, detail="Admin already exists")

    await db.refresh(user)
    token = create_admin_token(user.username)
    return {"access_token": token, "token_type": "bearer"}

@router.post("/login", response_model=AdminToken)
async def login(req: AdminLogin, request: Request, db: AsyncSession = Depends(get_db)):
    client_ip = get_client_ip(request)
    username = req.username.strip()

    retry_after = login_throttle.lockout_remaining(client_ip, username)
    if retry_after > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = await db.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        # Spend equivalent bcrypt time so a missing user is indistinguishable
        # from a wrong password.
        burn_password_comparison(req.password)
        login_throttle.record_failure(client_ip, username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not verify_password(req.password, user.password_hash):
        login_throttle.record_failure(client_ip, username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    login_throttle.record_success(client_ip, username)
    token = create_admin_token(user.username)
    await create_audit_log(
        db,
        admin_id=user.id,
        action="ADMIN_LOGIN",
        target=f"Admin:{user.id}",
        details=f"Admin '{user.username}' signed in"
    )
    return {"access_token": token, "token_type": "bearer"}

@router.post("/logout", response_model=LogoutResponse)
async def logout(
    current_user: AdminUser = Depends(get_current_admin),
    token: str = Depends(oauth2_scheme),
):
    """Invalidate the presented access token server-side.

    A browser clearing its localStorage is not a sign-out: the token stays valid
    until it expires. This blacklists the `jti` until then.
    """
    revoke_admin_token(token)
    return {"status": "success", "message": "Token dicabut."}
