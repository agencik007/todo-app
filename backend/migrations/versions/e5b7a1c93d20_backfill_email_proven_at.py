"""backfill email_proven_at

Revision ID: e5b7a1c93d20
Revises: 0b66bf09afdc
Create Date: 2026-12-10 10:00:00.000000

Accounts verified by an emailed link before this release, and any verified
since the proof column was added, have no `email_proven_at`. Without it they
would count as unproven, and the first proof (a password reset, say) would
remove sign-in methods of someone who already holds the mailbox. An account
with a linked identity is left alone: a provider vouched for it, which is not
a proof.

The downgrade does nothing: it cannot tell which rows this changed, and
clearing every `email_proven_at` would also clear real proofs. This backfill
is only correct while no provider keys exist in production, as it assumes
that a verified account without an identity was verified by a link.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5b7a1c93d20"
down_revision: str | Sequence[str] | None = "0b66bf09afdc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKFILL_SQL = sa.text(
    """
    UPDATE users
    SET email_proven_at = now()
    WHERE is_verified
      AND email_proven_at IS NULL
      AND NOT EXISTS (
        SELECT 1 FROM oauth_accounts WHERE oauth_accounts.user_id = users.id
      )
    """
)


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(BACKFILL_SQL)


def downgrade() -> None:
    """Downgrade schema: nothing to undo, see the module docstring."""
