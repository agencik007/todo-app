"""add_social_login

Revision ID: a3f1c9d4e7b2
Revises: 609bf8a712f0
Create Date: 2026-12-08 12:00:00.000000

Linked provider identities, accounts without a password, proof of the mailbox
and the account deletion token. Every account that is already verified got
there through an emailed link, so its email is marked as proven.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a3f1c9d4e7b2"
down_revision: str | Sequence[str] | None = "609bf8a712f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    oauth_provider = postgresql.ENUM("GOOGLE", "GITHUB", name="oauthprovider")
    oauth_provider.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "oauth_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "provider",
            postgresql.ENUM(name="oauthprovider", create_type=False),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "subject", name="uq_oauth_accounts_provider_subject"
        ),
        sa.UniqueConstraint(
            "user_id", "provider", name="uq_oauth_accounts_user_provider"
        ),
    )

    op.add_column(
        "users",
        sa.Column("email_proven_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users", sa.Column("account_deletion_token", sa.String(), nullable=True)
    )
    op.add_column(
        "users",
        sa.Column(
            "account_deletion_expires_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.create_index(
        op.f("ix_users_account_deletion_token"),
        "users",
        ["account_deletion_token"],
        unique=False,
    )
    op.alter_column(
        "users", "hashed_password", existing_type=sa.String(), nullable=True
    )

    op.execute("UPDATE users SET email_proven_at = now() WHERE is_verified IS TRUE")


def downgrade() -> None:
    """Downgrade schema."""
    # An empty hash matches no password, so these accounts stay locked until
    # their owners reset it.
    op.execute("UPDATE users SET hashed_password = '' WHERE hashed_password IS NULL")
    op.alter_column(
        "users", "hashed_password", existing_type=sa.String(), nullable=False
    )
    op.drop_index(op.f("ix_users_account_deletion_token"), table_name="users")
    op.drop_column("users", "account_deletion_expires_at")
    op.drop_column("users", "account_deletion_token")
    op.drop_column("users", "email_proven_at")
    op.drop_table("oauth_accounts")
    postgresql.ENUM(name="oauthprovider").drop(op.get_bind(), checkfirst=True)
