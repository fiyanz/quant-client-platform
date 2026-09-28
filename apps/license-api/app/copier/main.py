"""ASGI entry point for the copier service.

Runs as its own process inside the same container as the license API, on its own
port. Separate because it has a different blast radius: the API serves the admin
dashboard and licence checks, while this one accepts trade instructions from the
internet. Keeping them apart means an overload or a bug here cannot take the
admin surface down with it, and the copier can be restarted or rate-limited on
its own terms.
"""

from fastapi import FastAPI

from app.copier.routes import router as copier_router
from app.core.config import settings

app = FastAPI(
    title="Copier service",
    version="0.1.0",
    docs_url=None if not settings.ENABLE_API_DOCS else "/docs",
    redoc_url=None,
)

# Browsers never call this; the callers are MQL clients. CORS is left off on
# purpose so an accidental web origin cannot post signals from a page.
app.include_router(copier_router, prefix="/v1/copier", tags=["copier"])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "copier"}
