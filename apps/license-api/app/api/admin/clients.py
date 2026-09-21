from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, Client
from app.schemas.client import ClientCreate, ClientResponse, ClientUpdate

router = APIRouter()

@router.get("", response_model=list[ClientResponse])
async def list_clients(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Client).order_by(Client.id.desc()))
    return result.scalars().all()

@router.post("", response_model=ClientResponse)
async def create_client(req: ClientCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = Client(name=req.name, contact=req.contact)
    db.add(client)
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
    await db.commit()
    await db.refresh(client)
    return client

@router.delete("/{id}")
async def delete_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = await db.get(Client, id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    await db.delete(client)
    await db.commit()
    return {"status": "success", "message": f"Client {id} deleted"}
