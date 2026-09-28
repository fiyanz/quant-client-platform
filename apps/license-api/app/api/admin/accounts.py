from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_admin, get_db
from app.models.models import Account, AdminUser, Client, License
from app.schemas.account import AccountCreate, AccountResponse, AccountUpdate
from app.services.admin_service import create_audit_log

router = APIRouter()

async def _fetch_account(db: AsyncSession, account_id: int) -> Account | None:
    """Re-read an account with its client loaded, for responses that need it."""
    return await db.scalar(
        select(Account).options(selectinload(Account.client)).where(Account.id == account_id)
    )


@router.get("", response_model=list[AccountResponse])
async def list_accounts(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin),
    client_id: int | None = Query(None, ge=1, description="Filter by client"),
):
    """List accounts.

    ``client_id`` used to be sent by the admin UI but silently ignored here, so
    the "Filter by client" dropdown had no effect at all.

    ``client_name`` is resolved here rather than in the browser: the table used to
    print the raw client_id, which told the operator nothing they could act on.
    """
    stmt = select(Account).options(selectinload(Account.client)).order_by(Account.id.desc())
    if client_id is not None:
        stmt = stmt.where(Account.client_id == client_id)
    result = await db.execute(stmt)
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
        client_id=req.client_id
    )
    db.add(acc)
    await db.flush()  # assign the primary key without committing yet
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="CREATE_ACCOUNT",
        target=f"Account:{acc.id}",
        details=f"Created account {acc.account_number} ({acc.broker_server}) for Client #{acc.client_id}"
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Nomor akun '{req.account_number}' pada broker '{req.broker_server}' sudah terdaftar."
        )
    return await _fetch_account(db, acc.id)

@router.get("/{id}", response_model=AccountResponse)
async def get_account(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await _fetch_account(db, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    return acc

@router.put("/{id}", response_model=AccountResponse)
async def update_account(id: int, req: AccountUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await _fetch_account(db, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    if req.account_type is not None:
        acc.account_type = req.account_type
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_ACCOUNT",
        target=f"Account:{acc.id}",
        details=f"Updated account {acc.account_number} (type: {acc.account_type})"
    )
    await db.commit()
    return await _fetch_account(db, acc.id)

@router.delete("/{id}")
async def delete_account(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    acc = await _fetch_account(db, id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    acc_num = acc.account_number

    # Licences are deleted first, in the application rather than the schema.
    # licenses.account_id has no ON DELETE CASCADE, so deleting an account that
    # still had one raised ForeignKeyViolation and the UI only showed a generic
    # failure with no way to tell what blocked it. Activations cascade from
    # licenses at the database level, so removing the licence removes them.
    # Validation logs are kept on purpose: they are the audit trail of what the
    # account did, and they do not reference accounts.
    licences = list(
        (
            await db.scalars(select(License).where(License.account_id == id))
        ).all()
    )
    for lic in licences:
        await db.delete(lic)

    await db.delete(acc)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="DELETE_ACCOUNT",
        target=f"Account:{id}",
        details=(
            f"Deleted account {acc_num} together with "
            f"{len(licences)} license(s)"
            if licences
            else f"Deleted account {acc_num}"
        )
    )
    await db.commit()
    return {
        "status": "success",
        "message": f"Account {id} deleted",
        "deleted_licenses": len(licences),
    }
