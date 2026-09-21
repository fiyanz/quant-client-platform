from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import Account, AdminUser
from app.schemas.account import AccountCreate, AccountResponse, AccountUpdate

router = APIRouter()

@router.get("", response_model=list[AccountResponse])
async def list_accounts(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Account).order_by(Account.id.desc()))
    return result.scalars().all()

@router.post("", response_model=AccountResponse)
async def create_account(req: AccountCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = Account(
        account_number=req.account_number,
        broker_server=req.broker_server,
        account_type=req.account_type,
        ib_verified=req.ib_verified,
        client_id=req.client_id
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return acc

@router.get("/{id}", response_model=AccountResponse)
async def get_account(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await db.get(Account, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    return acc

@router.put("/{id}", response_model=AccountResponse)
async def update_account(id: int, req: AccountUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await db.get(Account, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    if req.account_type is not None:
        acc.account_type = req.account_type
    if req.ib_verified is not None:
        acc.ib_verified = req.ib_verified
    await db.commit()
    await db.refresh(acc)
    return acc

@router.delete("/{id}")
async def delete_account(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await db.get(Account, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.delete(acc)
    await db.commit()
    return {"status": "success", "message": f"Account {id} deleted"}
