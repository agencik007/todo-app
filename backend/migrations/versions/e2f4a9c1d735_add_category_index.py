"""add category index

Revision ID: e2f4a9c1d735
Revises: b7d41f8a2c90
Create Date: 2026-12-13

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e2f4a9c1d735"
down_revision: str | Sequence[str] | None = "b7d41f8a2c90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # The server default covers inserts by the previous release, which keeps
    # running while the deploy migrates.
    op.add_column(
        "categories",
        sa.Column("index", sa.Integer(), server_default="0", nullable=False),
    )
    # Keep the order users see now: newest first. Categories from onboarding
    # share created_at and show oldest first, hence id ascending for ties.
    op.execute(
        """
        UPDATE categories SET "index" = ordered.position
        FROM (
            SELECT id, ROW_NUMBER() OVER (
                PARTITION BY user_id ORDER BY created_at DESC, id
            ) - 1 AS position
            FROM categories
        ) AS ordered
        WHERE categories.id = ordered.id
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("categories", "index")
