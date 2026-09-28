"""Create the ``copy_signals`` table for the copier service.

Trade signals used to travel over a public ntfy.sh topic, which anyone could read
and forge. They now go through this platform's own endpoint, so every signal
lands in a table the operator can inspect and the slaves poll in order.

``signal_key`` is unique and is the deduplication point. A slave asks for
"everything after row N", so a redelivered signal -- a retried publish after a
timeout, or a slave reconnecting after a drop -- would otherwise open a second
position for the same entry. Uniqueness is a database guarantee rather than an
application check, so two concurrent publishes cannot race into two rows.

``sent_at`` carries the master's clock, not the server's. Staleness has to be
judged against when the trade actually happened, which is the only value the
slave can compare against its own age limit. Stored as naive UTC like every other
timestamp in this schema.

Written as raw ``IF NOT EXISTS`` DDL rather than ``op.create_table``, matching
0003, 0005 and 0006. The legacy-adoption path stamps the baseline on a database
that a previous entrypoint built with ``create_all``, which already created this
table; a bare CREATE TABLE would abort the upgrade and take the API down with it.

Revision ID: 0007_copy_signals
Revises: 0006_license_activations
Create Date: 2026-09-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_copy_signals"
down_revision: str | Sequence[str] | None = "0006_license_activations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS copy_signals (
            id SERIAL PRIMARY KEY,
            signal_key VARCHAR(64) NOT NULL,
            account_id INTEGER NOT NULL,
            action VARCHAR(16) NOT NULL,
            symbol VARCHAR(32) NOT NULL,
            magic BIGINT NOT NULL DEFAULT 0,
            volume DOUBLE PRECISION NOT NULL DEFAULT 0.01,
            sl DOUBLE PRECISION,
            tp DOUBLE PRECISION,
            comment VARCHAR(64),
            sent_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            received_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_copy_signals_signal_key UNIQUE (signal_key)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_copy_signals_account_id ON copy_signals (account_id)")
    # Serves the only query the slaves make: "newest since N for this account".
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_copy_signals_account_sent_at "
        "ON copy_signals (account_id, sent_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS copy_signals")
