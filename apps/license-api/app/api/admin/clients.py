from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser, Client
from app.schemas.client import ClientCreate, ClientResponse

router = APIRouter()

@router.get("", response_model=list[ClientResponse])
async def list_clients(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    result = await db.execute(select(Client))
    return result.scalars().all()

@router.post("", response_model=ClientResponse)
async def create_client(req: ClientCreate, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    client = Client(name=req.name, contact=req.contact)
    db.add(client)
    await db.commit()
    await db.refresh(client)
    return client

@router.get("/{id}")
async def get_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    pass

@router.put("/{id}")
async def update_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    pass

@router.delete("/{id}")
async def delete_client(id: int, db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    pass
