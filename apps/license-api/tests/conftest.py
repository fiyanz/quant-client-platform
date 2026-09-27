"""Shared pytest fixtures.

The suite runs against **PostgreSQL**, not SQLite. That is deliberate: SQLite
accepted constructs PostgreSQL rejects, and it hid a real bug during the Alembic
work (`asyncio.run()` inside a running loop, which only fails on the asyncpg
driver). Portable-DDL is not the same as portable-behaviour.

Point it at a throwaway database, e.g.:

    TEST_DATABASE_URL=postgresql+asyncpg://pg:pw@127.0.0.1:5432/license_api_test pytest

Falls back to DATABASE_URL. If neither is set the suite fails loudly rather than
silently testing against the wrong engine.
"""

import os

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_db
from app.core import token_revocation
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.services import app_settings, login_throttle, nonce_store

TEST_DATABASE_URL_ENV = (
    os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
)


def _resolve_test_database_url() -> str:
    """Called lazily by the ``engine`` fixture, not at import time.

    Only the tests that touch a database need this. The protocol-vector tests are
    pure cryptography and must stay runnable without one -- otherwise CI workflows
    that exist purely to check the crypto (protocol-check.yml) would need a
    PostgreSQL service for no reason.
    """
    if not TEST_DATABASE_URL_ENV:
        pytest.fail(
            "No PostgreSQL database configured. Set TEST_DATABASE_URL "
            "(preferred) or DATABASE_URL to a postgresql+asyncpg:// URL."
        )
    if not TEST_DATABASE_URL_ENV.startswith("postgresql"):
        pytest.fail(
            "These tests must run on PostgreSQL, but the configured URL is "
            f"{TEST_DATABASE_URL_ENV.split('://', 1)[0]}. Set TEST_DATABASE_URL to a "
            "postgresql+asyncpg:// URL."
        )
    return TEST_DATABASE_URL_ENV


def _configure(database_url: str) -> None:
    """Point the application settings at the test database."""
    settings.DATABASE_URL = database_url
    os.environ["DATABASE_URL"] = database_url


@pytest.fixture(autouse=True)
def _reset_process_local_stores():
    """Nonce store, token denylist, login counters and the settings cache are
    all process-local module state; without this they leak between tests."""
    nonce_store.reset()
    token_revocation.reset()
    login_throttle.reset()
    app_settings.invalidate_cache()
    yield
    nonce_store.reset()
    token_revocation.reset()
    login_throttle.reset()
    app_settings.invalidate_cache()


@pytest.fixture(autouse=True)
def _enable_admin_bootstrap():
    """Opt in to the admin bootstrap route for the suite.

    The shipped default is ``ALLOW_ADMIN_REGISTER=False``; the disabled
    behaviour itself is asserted in test_admin_security.py.
    """
    previous = settings.ALLOW_ADMIN_REGISTER
    settings.ALLOW_ADMIN_REGISTER = True
    yield
    settings.ALLOW_ADMIN_REGISTER = previous


@pytest_asyncio.fixture(scope="session")
async def engine():
    """Rebuild the schema in the dedicated test database, once per session."""
    _configure(_resolve_test_database_url())
    test_engine = create_async_engine(_resolve_test_database_url(), poolclass=NullPool, echo=False)
    async with test_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield test_engine
    async with test_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await test_engine.dispose()

@pytest_asyncio.fixture()
async def db_session(engine):
    AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with AsyncSessionLocal() as session:
        yield session

@pytest_asyncio.fixture()
async def client(db_session):
    async def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    from httpx import ASGITransport
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
