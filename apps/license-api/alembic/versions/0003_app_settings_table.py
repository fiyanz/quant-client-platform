"""Create the ``app_settings`` table idempotently.

Why this is not part of the baseline
-----------------------------------
A deployment created before Alembic was wired up is *stamped* at the baseline
rather than replaying it, so anything the baseline creates never runs there.
The baseline was generated from the schema as it stood at that point, and
``app_settings`` did not exist yet -- the table was added later, for persisted
runtime settings (the kill switch in particular).

Without this revision, a legacy database would end up with no ``app_settings``
table at all: the settings API would raise on every read and write, and the
platform-wide emergency stop would be broken in exactly the deployments that
have been running longest.

``IF NOT EXISTS`` makes it a no-op on a fresh install, where the baseline
already created the table.

Revision ID: 0003_app_settings_table
Revises: 0002_validation_log_indexes
Create Date: 2026-09-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_app_settings_table"
down_revision: str | Sequence[str] | None = "0002_validation_log_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            key VARCHAR NOT NULL PRIMARY KEY,
            value VARCHAR NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS app_settings")
