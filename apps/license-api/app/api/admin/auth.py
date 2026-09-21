from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.security import create_admin_token, hash_password, verify_password
from app.models.models import AdminUser
from app.schemas.admin import AdminCreate, AdminLogin, AdminToken

router = APIRouter()

@router.post("/register", response_model=AdminToken)
async def register(req: AdminCreate, db: AsyncSession = Depends(get_db)):
    stmt = select(AdminUser)
    result = await db.execute(stmt)
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Admin already exists")
    
    user = AdminUser(username=req.username, password_hash=hash_password(req.password))
    db.add(user)
    await db.commit()
    
    token = create_admin_token(user.username)
    return {"access_token": token, "token_type": "bearer"}

@router.post("/login", response_model=AdminToken)
async def login(req: AdminLogin, db: AsyncSession = Depends(get_db)):
    stmt = select(AdminUser).where(AdminUser.username == req.username)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = create_admin_token(user.username)
    from app.services.admin_service import create_audit_log
    await create_audit_log(
        db,
        admin_id=user.id,
        action="ADMIN_LOGIN",
        target=f"Admin:{user.id}",
        details=f"Admin '{user.username}' signed in"
    )
    return {"access_token": token, "token_type": "bearer"}
