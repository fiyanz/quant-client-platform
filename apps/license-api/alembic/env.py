"""Alembic environment.

The database URL comes from ``app.core.config.settings`` (i.e. ``DATABASE_URL``),
not from alembic.ini. This file previously read ``config.get_main_option(
"sqlalchemy.url")``, which was a hardcoded localhost default in alembic.ini --
so every migration command silently targeted a different database than the one
the API was actually using.
"""

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

if config.config_file_name is not None:
    # disable_existing_loggers must stay False. Alembic's fileConfig() defaults to
    # True, which silences every logger that was already created -- including the
    # application's `license-api.*` loggers when migrations run in-process (as in
    # the test suite). That makes operator-facing warnings vanish without any error.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Make the app importable when alembic is invoked from outside the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.models.models  # noqa: F401  (imported for its side effect: registers tables)
from app.core.config import settings
from app.db.base import Base

target_metadata = Base.metadata

config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)


def run_migrations_offline() -> None:
    """Run migrations without a DBAPI, emitting SQL to the script output."""
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
