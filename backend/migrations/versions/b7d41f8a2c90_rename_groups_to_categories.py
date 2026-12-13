"""rename groups to categories

Revision ID: b7d41f8a2c90
Revises: 6a80c559b367
Create Date: 2026-12-13 18:00:00

Written by hand: autogenerate sees a dropped table and a new one, which would
delete every group and unassign every todo. Only names change here.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d41f8a2c90"
down_revision: str | Sequence[str] | None = "6a80c559b367"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(old: str, new: str, column: tuple[str, str]) -> None:
    """Rename the table and everything named after it (old/new: plural names)."""
    old_one, new_one = column
    color_old, color_new = f"{old_one}color", f"{new_one}color"

    op.rename_table(old, new)
    op.execute(f"ALTER TYPE {color_old} RENAME TO {color_new}")
    op.execute(f"ALTER SEQUENCE {old}_id_seq RENAME TO {new}_id_seq")
    # Renaming a primary key constraint renames its index too.
    op.execute(f"ALTER TABLE {new} RENAME CONSTRAINT {old}_pkey TO {new}_pkey")
    op.execute(
        f"ALTER TABLE {new} RENAME CONSTRAINT {old}_user_id_fkey TO {new}_user_id_fkey"
    )
    op.execute(f"ALTER INDEX ix_{old}_id RENAME TO ix_{new}_id")
    op.execute(f"ALTER INDEX ix_{old}_user_id RENAME TO ix_{new}_user_id")

    op.alter_column("todos", f"{old_one}_id", new_column_name=f"{new_one}_id")
    op.execute(
        f"ALTER TABLE todos RENAME CONSTRAINT todos_{old_one}_id_fkey"
        f" TO todos_{new_one}_id_fkey"
    )
    op.execute(f"ALTER INDEX ix_todos_{old_one}_id RENAME TO ix_todos_{new_one}_id")


def _drop_empty_leftovers() -> None:
    """
    Remove the empty "categories" table the app may have made on its own.

    At startup main.py runs create_all(), so a backend that reloaded the new
    models before this migration ran (development) has already created the
    table, its sequence and the enum type.
    """
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("categories"):
        if bind.execute(sa.text("SELECT count(*) FROM categories")).scalar():
            raise RuntimeError(
                'Both "groups" and "categories" hold rows; merge them by hand first.'
            )
        op.drop_table("categories")
    op.execute("DROP TYPE IF EXISTS categorycolor")


def upgrade() -> None:
    """Upgrade schema."""
    _drop_empty_leftovers()
    _rename("groups", "categories", ("group", "category"))


def downgrade() -> None:
    """Downgrade schema."""
    _rename("categories", "groups", ("category", "group"))
