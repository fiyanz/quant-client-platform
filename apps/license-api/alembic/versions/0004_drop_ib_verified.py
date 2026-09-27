"""Drop the obsolete ``ib_verified`` column from ``accounts``.

Why
---
Onboarding no longer requires clients to open an account through an Introducing
Broker link -- they may use any broker. The column was never read by the
licence validation path (``find_by_account`` matches on ``account_number`` +
``broker_server`` only), it was hard-coded to ``True`` on onboard, and the admin
UI presented it as a "Pending (Click to Verify)" toggle that changed nothing
about whether an account could trade. It was dead weight that actively
misrepresented the process.

``IF EXISTS`` keeps this safe on both paths: a fresh install (0001 creates the
column, this drops it) and a pre-Alembic database (stamped at the baseline, this
drops it).

Revision ID: 0004_drop_ib_verified
Revises: 0003_app_settings_table
Create Date: 2026-09-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_drop_ib_verified"
down_revision: str | Sequence[str] | None = "0003_app_settings_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE accounts DROP COLUMN IF EXISTS ib_verified")


def downgrade() -> None:
    # Values cannot be recovered; every account returns to "unverified", which
    # matches how the column behaved in practice anyway.
    op.execute(
        "ALTER TABLE accounts ADD COLUMN IF NOT EXISTS "
        "ib_verified BOOLEAN NOT NULL DEFAULT false"
    )
