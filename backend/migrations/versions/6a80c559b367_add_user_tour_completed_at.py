"""add user tour completed at

Revision ID: 6a80c559b367
Revises: e5b7a1c93d20
Create Date: 2026-12-12 21:10:16.024770

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6a80c559b367"
down_revision: str | Sequence[str] | None = "e5b7a1c93d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("tour_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Existing users must never be interrupted by the guided tour.
    op.execute("UPDATE users SET tour_completed_at = now()")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "tour_completed_at")
