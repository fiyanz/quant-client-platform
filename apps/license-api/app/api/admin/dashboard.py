from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.models.models import AdminUser

router = APIRouter()

@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_db), current_user: AdminUser = Depends(get_current_admin)):
    return {"total_clients": 0, "total_accounts": 0, "total_licenses": 0}
