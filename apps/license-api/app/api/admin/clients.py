from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.clock import utcnow
from app.core.security import generate_license_key
from app.models.models import Account, AdminUser, Client, License
from app.schemas.account import AccountNumber, AccountType, BrokerServer
from app.schemas.client import ClientCreate, ClientResponse, ClientUpdate
from app.schemas.license import DurationType, DurationValue
from app.services.admin_service import create_audit_log
from app.services.license_service import calculate_expiry

router = APIRouter()

class ClientOnboardRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact: str = Field(default="", max_length=200)
    account_number: AccountNumber
    broker_server: BrokerServer
    account_type: AccountType = "real"
    issue_license: bool = True
    duration_type: DurationType = "monthly"
    duration_value: DurationValue = 1

@router.get("", response_model=list[ClientResponse])
async def list_clients(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Client).order_by(Client.id.desc()))
    return result.scalars().all()

@router.post("/onboard")
async def onboard_client(
    req: ClientOnboardRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Nama klien tidak boleh kosong.")
    if not req.account_number.strip():
        raise HTTPException(status_code=400, detail="Nomor akun MT4 tidak boleh kosong.")
    if not req.broker_server.strip():
        raise HTTPException(status_code=400, detail="Nama broker server tidak boleh kosong.")

    # 0. Check duplicate account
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

    # 1. Create Client
    client = Client(name=req.name.strip(), contact=req.contact.strip())
    db.add(client)
    await db.flush()

    # 2. Create Account
    acc = Account(
        account_number=req.account_number.strip(),
        broker_server=req.broker_server.strip(),
        account_type=req.account_type,
        client_id=client.id
    )
    db.add(acc)
    await db.flush()

    # 3. Issue License if requested
    lic_obj = None
    if req.issue_license:
        starts_at = utcnow()
        expires_at = calculate_expiry(starts_at, req.duration_type, req.duration_value)
        lic_obj = License(
            account_id=acc.id,
            key=generate_license_key(),
            status="active",
            duration_type=req.duration_type,
            duration_value=req.duration_value,
            starts_at=starts_at,
            expires_at=expires_at,
            max_activations=1
        )
        db.add(lic_obj)
        await db.flush()

    # 4. Audit Log
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="ONBOARD_CLIENT",
        target=f"Client:{client.id}",
        details=f"Onboarded '{req.name}', Acc: {req.account_number} ({req.broker_server}), License: {'Issued' if lic_obj else 'None'}"
    )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Nomor akun '{req.account_number}' pada broker '{req.broker_server}' sudah terdaftar."
        )

    await db.refresh(client)
    await db.refresh(acc)
    if lic_obj:
        await db.refresh(lic_obj)

    return {
        "status": "success",
        "client": {
            "id": client.id,
            "name": client.name,
            "contact": client.contact,
        },
        "account": {
            "id": acc.id,
            "account_number": acc.account_number,
            "broker_server": acc.broker_server,
            "account_type": acc.account_type,
        },
        "license": {
            "id": lic_obj.id,
            "key": lic_obj.key,
            "status": lic_obj.status,
            "expires_at": lic_obj.expires_at.isoformat() if lic_obj else None,
        } if lic_obj else None
    }

@router.post("", response_model=ClientResponse)
async def create_client(req: ClientCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = Client(name=req.name, contact=req.contact)
    db.add(client)
    await db.flush()  # assign the primary key without committing yet
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="CREATE_CLIENT",
        target=f"Client:{client.id}",
        details=f"Created client {client.name}"
    )
    await db.commit()
    await db.refresh(client)
    return client

@router.get("/{id}", response_model=ClientResponse)
async def get_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = await db.get(Client, id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client

@router.put("/{id}", response_model=ClientResponse)
async def update_client(id: int, req: ClientUpdate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = await db.get(Client, id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    if req.name is not None:
        client.name = req.name
    if req.contact is not None:
        client.contact = req.contact
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="UPDATE_CLIENT",
        target=f"Client:{client.id}",
        details=f"Updated client {client.name}"
    )
    await db.commit()
    await db.refresh(client)
    return client

@router.delete("/{id}")
async def delete_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = await db.get(Client, id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    name = client.name
    await db.delete(client)
    await create_audit_log(
        db,
        admin_id=current_user.id,
        action="DELETE_CLIENT",
        target=f"Client:{id}",
        details=f"Deleted client {name}"
    )
    await db.commit()
    return {"status": "success", "message": f"Client {id} deleted"}

