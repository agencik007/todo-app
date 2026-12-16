"""
API token service - personal access tokens for scripts and integrations.
"""

import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages
from models.api_token import ApiToken, ApiTokenScope
from models.user import User
from services.auth_service import hash_one_time_token, lock_user

# Every raw token starts with this, so a token can be told from a JWT (and
# found by secret scanners) without a database lookup.
API_TOKEN_PREFIX = "tda_"
# How much of the raw token is kept in plain text to tell tokens apart
DISPLAYED_PREFIX_LENGTH = 12
MAX_API_TOKENS_PER_USER = 20
# last_used_at is written at most this often, not on every request
LAST_USED_RESOLUTION = timedelta(minutes=1)


class ApiTokenRejected(Exception):
    """A token cannot be created; ``code`` says why."""

    def __init__(self, code: ApiMessages) -> None:
        super().__init__(code.value)
        self.code = code


def is_api_token(token: str) -> bool:
    """Whether a bearer token is an API token rather than an access token."""
    return token.startswith(API_TOKEN_PREFIX)


def _is_live(token: ApiToken, user: User, now: datetime) -> bool:
    """Whether the token has neither expired nor outlived the user's sessions."""
    return token.session_version == user.session_version and (
        token.expires_at is None or token.expires_at > now
    )


def _live_tokens_filter(user: User, now: datetime) -> tuple:
    """Query conditions matching the user's live tokens."""
    return (
        ApiToken.user_id == user.id,
        ApiToken.session_version == user.session_version,
        or_(ApiToken.expires_at.is_(None), ApiToken.expires_at > now),
    )


def list_api_tokens(db: Session, user: User) -> list[ApiToken]:
    """
    List the user's tokens that still work, newest first.

    Args:
        db: Database session.
        user: The owner of the tokens.

    Returns:
        list[ApiToken]: Tokens that have neither expired nor been ended
        together with the user's sessions.
    """
    return (
        db.query(ApiToken)
        .filter(*_live_tokens_filter(user, datetime.now(UTC)))
        .order_by(ApiToken.created_at.desc(), ApiToken.id.desc())
        .all()
    )


def create_api_token(
    db: Session,
    user_id: int,
    seen_session_version: int,
    name: str,
    scopes: Sequence[ApiTokenScope],
    expires_in_days: int | None,
) -> tuple[ApiToken, str]:
    """
    Create a token for the user and commit.

    Runs under the user lock and refuses when the user's sessions ended after
    the request was authenticated: a token created then would outlive the
    password reset (or other event) that ended them. Tokens that no longer
    work are deleted on the way.

    Args:
        db: Database session.
        user_id: ID of the owner.
        seen_session_version: The session_version the request was
            authenticated with.
        name: Name the user gave the token.
        scopes: What the token may do.
        expires_in_days: Lifetime in days, or None for a token that never
            expires.

    Returns:
        tuple[ApiToken, str]: The stored token and its raw value, which is not
        stored anywhere.

    Raises:
        ApiTokenRejected: API_TOKEN_SESSION_ENDED if the user's sessions ended,
            API_TOKEN_LIMIT_REACHED if the user has too many tokens.
    """
    user = lock_user(db, user_id)
    if user is None or user.session_version != seen_session_version:
        db.rollback()
        raise ApiTokenRejected(ApiMessages.API_TOKEN_SESSION_ENDED)

    now = datetime.now(UTC)
    db.query(ApiToken).filter(
        ApiToken.user_id == user.id,
        or_(
            ApiToken.session_version != user.session_version,
            ApiToken.expires_at <= now,
        ),
    ).delete(synchronize_session=False)

    live_count = db.query(ApiToken).filter(*_live_tokens_filter(user, now)).count()
    if live_count >= MAX_API_TOKENS_PER_USER:
        db.rollback()
        raise ApiTokenRejected(ApiMessages.API_TOKEN_LIMIT_REACHED)

    raw_token = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = ApiToken(
        user_id=user.id,
        name=name,
        token_hash=hash_one_time_token(raw_token),
        token_prefix=raw_token[:DISPLAYED_PREFIX_LENGTH],
        scopes=[ApiTokenScope(scope).value for scope in scopes],
        session_version=user.session_version,
        expires_at=(
            now + timedelta(days=expires_in_days)
            if expires_in_days is not None
            else None
        ),
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token, raw_token


def delete_api_token(db: Session, user: User, token_id: int) -> bool:
    """
    Delete one of the user's tokens, which stops working at once.

    Args:
        db: Database session.
        user: The owner.
        token_id: ID of the token.

    Returns:
        bool: False if the user has no token with that ID.
    """
    deleted = (
        db.query(ApiToken)
        .filter(ApiToken.id == token_id, ApiToken.user_id == user.id)
        .delete(synchronize_session=False)
    )
    db.commit()
    return deleted > 0


def find_api_token_user(db: Session, raw_token: str) -> tuple[ApiToken, User] | None:
    """
    Look up the token presented with a request and record its use.

    Args:
        db: Database session.
        raw_token: The bearer token, starting with API_TOKEN_PREFIX.

    Returns:
        tuple[ApiToken, User] | None: The token and its owner, or None if the
        token is unknown, expired or was ended together with the user's
        sessions.
    """
    token = (
        db.query(ApiToken)
        .filter(ApiToken.token_hash == hash_one_time_token(raw_token))
        .first()
    )
    if token is None:
        return None
    user = token.owner
    now = datetime.now(UTC)
    if not _is_live(token, user, now):
        return None

    if token.last_used_at is None or now - token.last_used_at >= LAST_USED_RESOLUTION:
        token.last_used_at = now
        db.commit()
    return token, user
