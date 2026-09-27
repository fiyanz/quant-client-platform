#!/usr/bin/env python3
"""Bring the database schema up to date on container start.

Why this exists
---------------
The original setup ran ``Base.metadata.create_all()`` at boot, because the
Alembic migration was a no-op. ``create_all`` creates missing *tables* but can
never alter an existing one, so no schema change had been possible on a live
deployment -- every one of them had to be worked around in application code.

Adoption rules
--------------
The baseline (``0001_baseline``) is the *current* schema. A database created
before this script existed already has that schema, so replaying the baseline
would fail with "relation already exists". It is therefore **stamped** (marked
applied) rather than run. Later revisions do real work and always execute.

    no alembic_version, no app tables  ->  upgrade head   (fresh install)
    no alembic_version, app tables     ->  stamp baseline, then upgrade head
    alembic_version present            ->  upgrade head

Usage:
    python scripts/migrate.py [--wait SECONDS] [--dry-run]
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings

BASELINE_REVISION = "0001_baseline"
ALEMBIC_VERSION_TABLE = "alembic_version"
# A table that only exists in a non-empty application schema.
SENTINEL_TABLE = "clients"


def plan(has_version_table: bool, has_app_tables: bool) -> str:
    """Decide the migration path. Pure, so it is directly unit-testable."""
    if has_version_table:
        return "upgrade"
    if has_app_tables:
        # Pre-Alembic database: the baseline is already true, just not recorded.
        return "stamp_then_upgrade"
    return "upgrade"


def _inspect_state(connection) -> tuple[bool, bool]:
    inspector = inspect(connection)
    names = set(inspector.get_table_names())
    return ALEMBIC_VERSION_TABLE in names, SENTINEL_TABLE in names


def _read_current_revision(connection) -> str | None:
    try:
        result = connection.execute(
            text(f"SELECT version_num FROM {ALEMBIC_VERSION_TABLE} LIMIT 1")
        )
        return result.scalar_one_or_none()
    except Exception:  # noqa: BLE001 - a missing table is the expected case here
        return None


async def _detect(engine) -> tuple[bool, bool, str | None]:
    async with engine.begin() as connection:
        has_version, has_app = await connection.run_sync(_inspect_state)
        revision = await connection.run_sync(_read_current_revision)
    return has_version, has_app, revision


def _alembic_config():
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    # env.py also sets this from settings; setting it here keeps offline and
    # programmatic invocations pointed at the right database too.
    cfg.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
    return cfg


def run_migrations(action: str) -> None:
    from alembic import command

    cfg = _alembic_config()
    if action == "stamp_then_upgrade":
        print(
            f"Existing schema detected without Alembic metadata. "
            f"Stamping baseline {BASELINE_REVISION} (its DDL is already present)."
        )
        command.stamp(cfg, BASELINE_REVISION)
    command.upgrade(cfg, "head")
    print("Migrations up to date.")


async def _wait_for_database(engine, timeout: int) -> bool:
    deadline = time.monotonic() + timeout
    attempt = 0
    while True:
        attempt += 1
        try:
            async with engine.begin() as connection:
                await connection.execute(text("SELECT 1"))
            return True
        except Exception as exc:  # noqa: BLE001 - any driver error means "not ready yet"
            if time.monotonic() >= deadline:
                print(f"Database still unreachable after {timeout}s: {exc}", file=sys.stderr)
                return False
            print(f"  attempt {attempt}: database not ready ({exc.__class__.__name__}), retrying...")
            await asyncio.sleep(2)


async def _prepare(wait_seconds: int, dry_run: bool) -> str:
    """Wait for the database and decide what to do. Returns the migration action.

    Kept async and separate from ``run_migrations`` on purpose: Alembic's env.py
    calls ``asyncio.run()`` internally, which raises if a loop is already
    running. Deciding inside the loop and applying outside it avoids that.
    """
    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    try:
        if not await _wait_for_database(engine, wait_seconds):
            raise SystemExit(1)

        has_version, has_app, revision = await _detect(engine)
        action = plan(has_version, has_app)

        print("--- migration plan ---")
        print(f"  alembic_version table : {'present' if has_version else 'absent'}")
        print(f"  application tables    : {'present' if has_app else 'absent'}")
        print(f"  recorded revision     : {revision or '(none)'}")
        print(f"  action                : {action}")

        if dry_run:
            print("Dry run: not applying anything.")
        return action
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply database migrations on startup")
    parser.add_argument(
        "--wait", type=int, default=60, help="Seconds to wait for the database (default: 60)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Report the plan without applying it"
    )
    args = parser.parse_args()

    # Detection runs in the event loop; the Alembic command must not.
    action = asyncio.run(_prepare(args.wait, args.dry_run))
    if args.dry_run:
        return

    run_migrations(action)


if __name__ == "__main__":
    main()
