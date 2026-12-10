"""
Proven email - whether someone has shown this app that they hold the mailbox.

A verified account can still be unproven: a provider vouched for the address,
or nobody has opened a link yet. Whoever set it up may not be its owner, so
the first real proof removes every way in that was added before it.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from config.oauth import OAuthProvider
from models.user import User
from services.auth_service import (
    end_issued_access_tokens,
    revoke_active_refresh_tokens,
)


def linked_providers(user: User) -> list[OAuthProvider]:
    """Providers the account has an identity of, in the order they are offered."""
    linked = {account.provider for account in user.oauth_accounts}
    return [provider for provider in OAuthProvider if provider in linked]


def mark_email_proven(user: User) -> None:
    """
    Record that the account's mailbox is proven, removing nothing.

    For a proof by someone who already has access to the account. Does not
    commit.
    """
    if user.email_proven_at is None:
        user.email_proven_at = datetime.now(UTC)


def prove_email(db: Session, user: User, *, keep_password: bool) -> list[OAuthProvider]:
    """
    Apply the first proof of the account's mailbox.

    Removes linked identities, push subscriptions, sessions (refresh and access
    tokens) and pending links, and marks the account verified and proven. Tasks and other data stay. An
    account that is already proven is left as it is.

    Flushes but does not commit, so the caller's own changes and the removal
    succeed or fail together. The user row stays locked until the caller's
    transaction ends.

    Args:
        db: Database session.
        user: The account whose mailbox was just proven.
        keep_password: True only if the caller has just set the password.

    Returns:
        list[OAuthProvider]: Providers that were disconnected.
    """
    # The lock of auth_service.lock_user, taken by selecting one column: a
    # reload would overwrite the password the caller may have just set.
    proven_at = db.execute(
        select(User.email_proven_at).where(User.id == user.id).with_for_update()
    ).scalar_one()
    if proven_at is not None or user.email_proven_at is not None:
        return []

    # Loaded before the lock, these lists could miss rows added since
    db.expire(user, ["oauth_accounts", "push_subscriptions"])
    removed = linked_providers(user)

    user.oauth_accounts.clear()
    # A stranger's browser would keep receiving task titles
    user.push_subscriptions.clear()
    revoke_active_refresh_tokens(db, user.id)
    end_issued_access_tokens(user)

    user.password_reset_token = None
    user.password_reset_expires_at = None
    user.email_verification_token = None
    user.email_verification_expires_at = None
    user.account_deletion_token = None
    user.account_deletion_expires_at = None
    if not keep_password:
        user.hashed_password = None

    user.is_verified = True
    mark_email_proven(user)
    db.flush()
    return removed
