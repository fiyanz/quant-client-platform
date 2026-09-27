"""Create the ``license_activations`` table.

``licenses.max_activations`` has always existed and been shown in the admin UI
("Max Terminals: 1"), but nothing ever read it: a license could be used from any
number of terminals. Each installation now gets a row here, counted per license.

The unique constraint is the enforcement point, not the application: it makes
"one terminal can never occupy two slots" a database guarantee, so two
concurrent validations from the same terminal cannot race into two rows.

``ON DELETE CASCADE`` means a slot disappears with its license. Renewing does
*not* clear it -- renewal updates the existing row, so a client keeps their slot
when they pay for another period.

Revision ID: 0006_license_activations
Revises: 0005_action_items
Create Date: 2026-09-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_license_activations"
down_revision: str | Sequence[str] | None = "0005_action_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS license_activations (
            id SERIAL PRIMARY KEY,
            license_id INTEGER NOT NULL REFERENCES licenses(id) ON DELETE CASCADE,
            terminal_id VARCHAR(64) NOT NULL,
            platform VARCHAR(16) NOT NULL DEFAULT 'mt4',
            first_seen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            last_seen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_license_activations_license_terminal UNIQUE (license_id, terminal_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_license_activations_license_id "
        "ON license_activations (license_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_license_activations_license_id")
    op.execute("DROP TABLE IF EXISTS license_activations")
