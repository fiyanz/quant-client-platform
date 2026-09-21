from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin.router import api_router as admin_router
from app.api.v1.health import router as health_router
from app.api.v1.license import router as license_router

app = FastAPI(title="License API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, tags=["health"])
app.include_router(license_router, prefix="/v1/license", tags=["license"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
