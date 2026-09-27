"""Index ``validation_logs`` for the dashboard and log queries.

This is the first revision that must actually execute against an existing
deployment, because the baseline is only stamped, never run, on databases that
already have the schema.

``validation_logs`` grows by one row per license validation (every EA checks in
roughly every three hours), and the dashboard filters it by time range, by
account, and by both -- without these indexes each dashboard load degrades into
a sequential scan of the whole table.

``CREATE INDEX IF NOT EXISTS`` is used deliberately so re-running against a
partially-migrated database is a no-op rather than an error.

Revision ID: 0002_validation_log_indexes
Revises: 0001_baseline
Create Date: 2026-09-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_validation_log_indexes"
down_revision: str | Sequence[str] | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (index name, columns) -- chosen from the queries that actually hit this table:
#   /admin/logs                  -> timestamp range + optional account filter
#   /admin/dashboard/stats       -> timestamp range
#   /admin/dashboard/trend       -> timestamp range
#   /admin/dashboard/action-needed-> timestamp range, grouped by account_number
INDEXES = [
    ("ix_validation_logs_timestamp", ["timestamp"]),
    ("ix_validation_logs_account_timestamp", ["account_number", "timestamp"]),
    ("ix_validation_logs_result_timestamp", ["result", "timestamp"]),
]


def upgrade() -> None:
    for name, columns in INDEXES:
        op.execute(
            f'CREATE INDEX IF NOT EXISTS "{name}" ON validation_logs ({", ".join(columns)})'
        )


def downgrade() -> None:
    for name, _ in reversed(INDEXES):
        op.execute(f'DROP INDEX IF EXISTS "{name}"')
