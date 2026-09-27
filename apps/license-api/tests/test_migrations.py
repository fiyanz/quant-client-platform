"""Migration tests, run against real PostgreSQL.

Alembic was previously a no-op, so the schema was created by
``Base.metadata.create_all()``. These tests cover the adoption path that replaces
it -- in particular the branch that matters in production: a database that
already has the schema and must be *stamped* rather than replayed.

Each test gets its own throwaway database, so the three scenarios (fresh,
legacy, already-managed) are exercised independently.

    TEST_DATABASE_URL=postgresql+asyncpg://pg:pw@127.0.0.1:5432/license_api_test pytest
"""

import asyncio
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.db.base import Base
from scripts.migrate import BASELINE_REVISION, plan, run_migrations
from tests.conftest import _resolve_test_database_url

EXPECTED_TABLES = {
    "admin_users",
    "app_settings",
    "clients",
    "accounts",
    "licenses",
    "releases",
    "validation_logs",
    "audit_logs",
    "action_items",
    "license_activations",
}
VALIDATION_LOG_INDEXES = {
    "ix_validation_logs_timestamp",
    "ix_validation_logs_account_timestamp",
    "ix_validation_logs_result_timestamp",
}
HEAD_REVISION = "0006_license_activations"


def _admin_url(url: str) -> str:
    """Same server, `postgres` maintenance database."""
    return url.rsplit("/", 1)[0] + "/postgres"


async def _create_database(name: str) -> None:
    engine = create_async_engine(_admin_url(_resolve_test_database_url()), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        await engine.dispose()


async def _drop_database(name: str) -> None:
    engine = create_async_engine(_admin_url(_resolve_test_database_url()), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        await engine.dispose()


async def _create_legacy_schema(engine) -> None:
    """Create the schema the way the old entrypoint did, then rewind it.

    Drops ``app_settings`` so the fixture matches a real deployment from before
    that table existed, rather than one built from today's models.
    """
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text("DROP TABLE IF EXISTS app_settings"))


async def _snapshot(url: str):
    """Tables, their columns, their indexes, and the recorded revision."""
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            tables = set(
                (
                    await connection.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                    )
                ).scalars().all()
            )
            columns, indexes = {}, {}
            for table in sorted(tables):
                columns[table] = set(
                    (
                        await connection.execute(
                            text(
                                "SELECT column_name FROM information_schema.columns "
                                "WHERE table_schema = 'public' AND table_name = :t"
                            ),
                            {"t": table},
                        )
                    ).scalars().all()
                )
                indexes[table] = set(
                    (
                        await connection.execute(
                            text(
                                "SELECT indexname FROM pg_indexes "
                                "WHERE schemaname = 'public' AND tablename = :t"
                            ),
                            {"t": table},
                        )
                    ).scalars().all()
                )
            revision = None
            if "alembic_version" in tables:
                revision = (
                    await connection.execute(text("SELECT version_num FROM alembic_version"))
                ).scalar_one()
            return tables, columns, indexes, revision
    finally:
        await engine.dispose()


@pytest.fixture
def pg_database():
    """A throwaway PostgreSQL database, yielded as a DATABASE_URL string."""
    name = f"mig_test_{uuid.uuid4().hex[:12]}"
    asyncio.run(_create_database(name))

    previous = settings.DATABASE_URL
    settings.DATABASE_URL = f"{_resolve_test_database_url().rsplit(chr(47), 1)[0]}/{name}"
    try:
        yield settings.DATABASE_URL
    finally:
        settings.DATABASE_URL = previous
        asyncio.run(_drop_database(name))


# ---------------------------------------------------------------------------
# Decision logic (no database needed)
# ---------------------------------------------------------------------------
def test_plan_fresh_database_runs_upgrade():
    assert plan(has_version_table=False, has_app_tables=False) == "upgrade"


def test_plan_legacy_database_is_stamped_before_upgrading():
    """Pre-Alembic databases already have the baseline schema; replaying it
    would fail with "relation already exists"."""
    assert plan(has_version_table=False, has_app_tables=True) == "stamp_then_upgrade"


def test_plan_managed_database_only_upgrades():
    assert plan(has_version_table=True, has_app_tables=True) == "upgrade"


# ---------------------------------------------------------------------------
# Fresh install
# ---------------------------------------------------------------------------
def test_fresh_database_gets_the_full_baseline(pg_database):
    run_migrations("upgrade")

    tables, _, indexes, revision = asyncio.run(_snapshot(pg_database))
    assert EXPECTED_TABLES <= tables
    assert revision == HEAD_REVISION
    assert VALIDATION_LOG_INDEXES <= indexes["validation_logs"]


def test_baseline_matches_the_models(pg_database):
    """A baseline that drifts from the ORM is worse than no baseline at all."""
    run_migrations("upgrade")

    _, columns, _, _ = asyncio.run(_snapshot(pg_database))
    modelled = {name: set(table.columns.keys()) for name, table in Base.metadata.tables.items()}

    for table_name in EXPECTED_TABLES:
        assert columns[table_name] == modelled[table_name], (
            f"{table_name} differs between the baseline migration and the model:\n"
            f"  migration: {sorted(columns[table_name])}\n"
            f"  model    : {sorted(modelled[table_name])}"
        )


# ---------------------------------------------------------------------------
# Legacy adoption
# ---------------------------------------------------------------------------
def test_legacy_database_is_adopted_not_replayed(pg_database):
    """Simulate a pre-Alembic database: tables exist, alembic_version does not.

    ``app_settings`` is dropped to match a real pre-existing deployment, which
    predates that table entirely. If the migration only stamped the baseline it
    would never be created, and the settings API plus the kill switch would be
    broken in the oldest deployments -- exactly the ones least likely to be
    re-tested by hand.
    """
    import app.models.models  # noqa: F401  (ensure metadata is populated)

    engine = create_async_engine(pg_database, poolclass=NullPool)
    asyncio.run(_create_legacy_schema(engine))
    asyncio.run(engine.dispose())

    tables, _, _, _ = asyncio.run(_snapshot(pg_database))
    assert "alembic_version" not in tables
    assert EXPECTED_TABLES - {"app_settings"} <= tables
    assert "app_settings" not in tables

    # This is the path a live deployment takes on its first restart.
    run_migrations("stamp_then_upgrade")

    tables, _, indexes, revision = asyncio.run(_snapshot(pg_database))
    assert "alembic_version" in tables
    assert revision == HEAD_REVISION
    # The baseline DDL was not replayed (it would have raised), and the
    # follow-up revisions did run.
    assert VALIDATION_LOG_INDEXES <= indexes["validation_logs"]
    # app_settings is created by 0003, not the baseline, precisely because the
    # baseline is skipped here.
    assert "app_settings" in tables


def test_migration_is_idempotent(pg_database):
    """The entrypoint runs on every container start; repeat runs must be no-ops."""
    run_migrations("upgrade")
    run_migrations("upgrade")
    run_migrations("stamp_then_upgrade")  # must not attempt a re-stamp

    tables, _, indexes, revision = asyncio.run(_snapshot(pg_database))
    assert EXPECTED_TABLES <= tables
    assert revision == HEAD_REVISION
    assert VALIDATION_LOG_INDEXES <= indexes["validation_logs"]


def test_migration_revisions_are_a_linear_chain():
    """A stamp target missing from versions/ fails at runtime, not in CI.

    Walks the chain rather than hardcoding parents, so adding a revision does
    not require editing this test.
    """
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    script = ScriptDirectory.from_config(cfg)

    baseline = script.get_revision(BASELINE_REVISION)
    assert baseline is not None, f"{BASELINE_REVISION} is not in versions/"
    assert baseline.down_revision is None, "the baseline must be the root revision"

    head = script.get_current_head()
    assert head == HEAD_REVISION
    assert script.get_heads() == [HEAD_REVISION], f"more than one head: {script.get_heads()}"

    # Single head, and every revision reachable from it exactly once.
    chain = [head]
    while script.get_revision(chain[-1]).down_revision is not None:
        parent = script.get_revision(chain[-1]).down_revision
        assert parent not in chain, f"cycle in the revision chain at {parent}"
        chain.append(parent)

    all_revisions = list(script.walk_revisions())
    assert chain[-1] == BASELINE_REVISION, f"chain does not start at the baseline: {chain}"
    assert len(chain) == len(all_revisions), (
        f"branching revision chain: reached {chain}, found {len(all_revisions)} revisions"
    )
