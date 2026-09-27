import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin.router import api_router as admin_router
from app.api.v1.health import router as health_router
from app.api.v1.license import router as license_router
from app.core.config import WEAK_ADMIN_SECRETS, settings

logger = logging.getLogger("license-api")

# Interactive docs enumerate every admin endpoint and its payload shape. They stay
# available for local development but docker-compose.yml sets
# ENABLE_API_DOCS=False for production deployments.
_DOCS_URL = "/docs" if settings.ENABLE_API_DOCS else None
_REDOC_URL = "/redoc" if settings.ENABLE_API_DOCS else None
_OPENAPI_URL = "/openapi.json" if settings.ENABLE_API_DOCS else None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # RFC 7518: HMAC-SHA256 keys shorter than the 256-bit hash size are weak.
    if len(settings.ADMIN_SECRET_KEY.encode()) < 32:
        logger.warning(
            "SECURITY: ADMIN_SECRET_KEY is shorter than 32 bytes. An HMAC-SHA256 key "
            "shorter than the hash size weakens every admin JWT it signs."
        )
    if settings.ADMIN_SECRET_KEY in WEAK_ADMIN_SECRETS:
        logger.warning(
            "SECURITY: ADMIN_SECRET_KEY is a well-known placeholder. Every admin "
            "JWT signed with it is forgeable. Set a random secret before exposing "
            "this service."
        )
    if not settings.ALLOW_ADMIN_REGISTER:
        logger.info("Admin bootstrap endpoint is disabled (ALLOW_ADMIN_REGISTER=false).")
    if not settings.ENABLE_API_DOCS:
        logger.info("Interactive API docs are disabled (ENABLE_API_DOCS=false).")
    yield


app = FastAPI(title="License API", lifespan=lifespan, docs_url=_DOCS_URL, redoc_url=_REDOC_URL, openapi_url=_OPENAPI_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Baseline response hardening.

    HSTS is intentionally absent here: it is only meaningful over TLS and is
    set by the gateway in the HTTPS config (docker/nginx/nginx.https.conf).
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    return response


app.include_router(health_router, tags=["health"])
app.include_router(license_router, prefix="/v1/license", tags=["license"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
