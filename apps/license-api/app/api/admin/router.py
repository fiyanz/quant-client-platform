from fastapi import APIRouter

from app.api.admin import accounts, auth, clients, dashboard, licenses, logs, releases

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(clients.router, prefix="/clients", tags=["clients"])
api_router.include_router(accounts.router, prefix="/accounts", tags=["accounts"])
api_router.include_router(licenses.router, prefix="/licenses", tags=["licenses"])
api_router.include_router(releases.router, prefix="/releases", tags=["releases"])
api_router.include_router(logs.router, prefix="/logs", tags=["logs"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
