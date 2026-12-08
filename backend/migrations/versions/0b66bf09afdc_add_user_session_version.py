"""add_user_session_version

Revision ID: 0b66bf09afdc
Revises: a3f1c9d4e7b2
Create Date: 2026-12-08 12:44:18.738270

A number carried by access tokens, so a password reset or the first proof of
the mailbox can end the ones already issued.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0b66bf09afdc"
down_revision: str | Sequence[str] | None = "a3f1c9d4e7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column(
            "session_version", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "session_version")
