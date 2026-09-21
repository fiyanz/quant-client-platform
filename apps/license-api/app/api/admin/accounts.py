from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import Account, AdminUser
from app.schemas.account import AccountCreate, AccountResponse

router = APIRouter()

@router.get("", response_model=list[AccountResponse])
async def list_accounts(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Account))
    return result.scalars().all()

@router.post("", response_model=AccountResponse)
async def create_account(req: AccountCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = Account(account_number=req.account_number, broker_server=req.broker_server, account_type=req.account_type, ib_verified=req.ib_verified, client_id=req.client_id)
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return acc

@router.get("/{id}")
async def get_account(id: int): pass
@router.put("/{id}")
async def update_account(id: int): pass
@router.delete("/{id}")
async def delete_account(id: int): pass
