"""Create the ``action_items`` table.

The dashboard's "Perlu Tindakan" panel used to be recomputed from rolling
windows on every request, so most of its categories expired on their own after
24 hours -- and "renew this licence" vanished the moment it was renewed, with no
trace that it had ever been flagged. Items are now tracked in this table with an
explicit lifecycle (open -> acknowledged -> resolved).

``IF NOT EXISTS`` keeps the revision safe to re-run on a partially migrated
database.

Revision ID: 0005_action_items
Revises: 0004_drop_ib_verified
Create Date: 2026-09-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_action_items"
down_revision: str | Sequence[str] | None = "0004_drop_ib_verified"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS action_items (
            id SERIAL PRIMARY KEY,
            item_type VARCHAR NOT NULL,
            item_key VARCHAR NOT NULL,
            severity VARCHAR NOT NULL DEFAULT 'warning',
            title VARCHAR NOT NULL,
            detail TEXT NOT NULL DEFAULT '{}',
            status VARCHAR NOT NULL DEFAULT 'open',
            occurrence_count INTEGER NOT NULL DEFAULT 1,
            first_seen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            last_seen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            acknowledged_at TIMESTAMP WITHOUT TIME ZONE,
            acknowledged_by INTEGER REFERENCES admin_users(id),
            resolved_at TIMESTAMP WITHOUT TIME ZONE,
            resolved_by INTEGER REFERENCES admin_users(id),
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_action_items_type_key UNIQUE (item_type, item_key)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_action_items_item_type ON action_items (item_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_action_items_item_key ON action_items (item_key)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_action_items_status ON action_items (status)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_action_items_status")
    op.execute("DROP INDEX IF EXISTS ix_action_items_item_key")
    op.execute("DROP INDEX IF EXISTS ix_action_items_item_type")
    op.execute("DROP TABLE IF EXISTS action_items")
