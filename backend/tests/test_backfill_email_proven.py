"""
Tests for the migration that marks accounts verified by link as proven.

It runs the migration's own SQL on rows made with the models.
"""

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.user import User

MIGRATION = (
    Path(__file__).resolve().parent.parent
    / "migrations"
    / "versions"
    / "e5b7a1c93d20_backfill_email_proven_at.py"
)


def _backfill_sql():
    spec = importlib.util.spec_from_file_location("backfill_email_proven", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BACKFILL_SQL


def _user(email: str, *, verified: bool, proven_at=None, identity=False) -> User:
    return User(
        email=email,
        hashed_password=None,
        is_active=True,
        is_verified=verified,
        email_proven_at=proven_at,
        oauth_accounts=[
            OAuthAccount(provider=OAuthProvider.GITHUB, subject=email, email=email)
        ]
        if identity
        else [],
    )


def test_backfill_marks_only_verified_accounts_without_identity(test_db):
    earlier = datetime(2026, 1, 1, tzinfo=UTC)
    test_db.add_all(
        [
            _user("link@example.com", verified=True),
            _user("provider@example.com", verified=True, identity=True),
            _user("unverified@example.com", verified=False),
            _user("proven@example.com", verified=True, proven_at=earlier),
        ]
    )
    test_db.commit()

    test_db.execute(_backfill_sql())
    test_db.commit()

    proven = {
        email: proven_at
        for email, proven_at in test_db.query(User.email, User.email_proven_at)
    }
    assert proven["link@example.com"] is not None
    assert proven["provider@example.com"] is None
    assert proven["unverified@example.com"] is None
    assert proven["proven@example.com"] == earlier  # not overwritten
