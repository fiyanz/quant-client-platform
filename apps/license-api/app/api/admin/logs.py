from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser

router = APIRouter()

@router.get("")
async def get_logs(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    return {"items": [], "total": 0, "page": 1, "size": 10}
