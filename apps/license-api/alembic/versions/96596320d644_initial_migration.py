"""Initial migration

Revision ID: 96596320d644
Revises: 
Create Date: 2026-09-21 16:12:33.373066

"""
from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = '96596320d644'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
