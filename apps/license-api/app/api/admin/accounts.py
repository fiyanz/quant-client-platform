from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import Account, AdminUser, Client
from app.schemas.account import AccountCreate, AccountResponse, AccountUpdate
from app.services.admin_service import create_audit_log

router = APIRouter()

@router.get("", response_model=list[AccountResponse])
async def list_accounts(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Account).order_by(Account.id.desc()))
    return result.scalars().all()

@router.post("", response_model=AccountResponse)
async def create_account(req: AccountCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    # 0. Check client exists
    client = await db.get(Client, req.client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Klien tidak ditemukan.")

    # 1. Check duplicate
    existing_acc = await db.scalar(
        select(Account).where(
            Account.account_number == req.account_number.strip(),
            Account.broker_server == req.broker_server.strip()
        )
    )
    if existing_acc:
        raise HTTPException(
            status_code=409,
            detail=f"Nomor akun '{req.account_number}' pada broker '{req.broker_server}' sudah terdaftar."
        )

    acc = Account(
        account_number=req.account_number.strip(),
        broker_server=req.broker_server.strip(),
        account_type=req.account_type,
        ib_verified=req.ib_verified,
        client_id=req.client_id
    )
    db.add(acc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Nomor akun '{req.account_number}' pada broker '{req.broker_server}' sudah terdaftar."
        )
    await db.refresh(acc)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="CREATE_ACCOUNT",
        target=f"Account:{acc.id}",
        details=f"Created account {acc.account_number} ({acc.broker_server}) for Client #{acc.client_id}"
    )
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
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_ACCOUNT",
        target=f"Account:{acc.id}",
        details=f"Updated account {acc.account_number} (ib_verified: {acc.ib_verified}, type: {acc.account_type})"
    )
    return acc

@router.delete("/{id}")
async def delete_account(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await db.get(Account, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    acc_num = acc.account_number
    await db.delete(acc)
    await db.commit()
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="DELETE_ACCOUNT",
        target=f"Account:{id}",
        details=f"Deleted account {acc_num}"
    )
    return {"status": "success", "message": f"Account {id} deleted"}
