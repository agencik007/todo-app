"""
Who may sign in with a provider identity, and who may connect one.

The identity is (provider, subject). An email address leads to an existing
account only when the provider is authoritative for it. An existing account is
judged and changed under its row lock, and both public functions end their own
transaction, so the lock is never left held.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages
from config.oauth import OAuthProvider, enabled_providers
from models.oauth_account import OAuthAccount
from models.user import User
from services.account_proof import mark_email_proven, prove_email
from services.auth_service import lock_user
from services.oauth_providers import ProviderProfile


class OAuthRejected(Exception):
    """A sign-in or connection the rules refuse; `code` says why."""

    def __init__(self, code: ApiMessages) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass
class SignInResult:
    """Who signed in and what it did to the account."""

    user: User
    created: bool
    linked: bool  # identity added to an existing account
    removed_providers: list[OAuthProvider]


@contextmanager
def _one_transaction(db: Session) -> Iterator[None]:
    """Commit what the block did, or roll all of it back."""
    try:
        yield
        db.commit()
    except IntegrityError as error:
        # From a flush or the commit: another request got there first
        db.rollback()
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED) from error
    except BaseException:
        db.rollback()
        raise


def _find_identity(db: Session, profile: ProviderProfile) -> OAuthAccount | None:
    """The link of this identity as stored now, if any."""
    return (
        db.query(OAuthAccount)
        .filter(
            OAuthAccount.provider == profile.provider,
            OAuthAccount.subject == profile.subject,
        )
        .populate_existing()
        .first()
    )


def _has_provider(db: Session, user_id: int, provider: OAuthProvider) -> bool:
    """Whether the account has an identity of this provider."""
    return (
        db.query(OAuthAccount.id)
        .filter(OAuthAccount.user_id == user_id, OAuthAccount.provider == provider)
        .first()
        is not None
    )


def _accounts_with_email(db: Session, email: str) -> list[User]:
    """Up to two accounts with this address in any case: two are already too many."""
    return db.query(User).filter(func.lower(User.email) == email.lower()).limit(2).all()


def _require_verified_email(profile: ProviderProfile) -> None:
    if not profile.email or not profile.email_verified:
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_EMAIL_NOT_VERIFIED)


def _require_active(user: User) -> None:
    if not user.is_active:
        raise OAuthRejected(ApiMessages.AUTH_INACTIVE_USER)


def _proves_email_of(profile: ProviderProfile, user: User) -> bool:
    """Whether the provider runs the mailbox this account is registered with."""
    return profile.authoritative and profile.email.lower() == user.email.lower()


def _new_identity(profile: ProviderProfile) -> OAuthAccount:
    return OAuthAccount(
        provider=profile.provider, subject=profile.subject, email=profile.email
    )


def _sign_in_linked(db: Session, profile: ProviderProfile, user_id: int) -> User:
    """Sign in with an identity that was linked to `user_id` a moment ago."""
    user = lock_user(db, user_id)
    # Looked up again: a first proof may have removed it while we waited
    identity = _find_identity(db, profile)
    if user is None or identity is None or identity.user_id != user.id:
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
    _require_active(user)

    if profile.email:
        identity.email = profile.email
    # Removes nothing: the same person holds the identity and the mailbox
    if _proves_email_of(profile, user):
        mark_email_proven(user)
    return user


def _create_account(db: Session, profile: ProviderProfile, language: str) -> User:
    user = User(
        email=profile.email,
        hashed_password=None,
        is_active=True,
        is_verified=True,
        language=language,
        oauth_accounts=[_new_identity(profile)],
    )
    if profile.authoritative:
        mark_email_proven(user)
    db.add(user)
    return user


def _link_by_email(db: Session, profile: ProviderProfile, user_id: int) -> SignInResult:
    """Open the account with the email of an authoritative profile."""
    user = lock_user(db, user_id)
    if user is None:
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
    _require_active(user)
    # On an unproven account the other identity goes with the first proof below
    if user.email_proven_at is not None and _has_provider(
        db, user.id, profile.provider
    ):
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_ACCOUNT_EXISTS)

    # Before adding the identity: the first proof deletes every one there is
    removed_providers = prove_email(db, user, keep_password=False)
    user.oauth_accounts.append(_new_identity(profile))
    return SignInResult(
        user=user, created=False, linked=True, removed_providers=removed_providers
    )


def sign_in_with_provider(
    db: Session, profile: ProviderProfile, language: str
) -> SignInResult:
    """
    Find, link or create the account a provider sign-in belongs to.

    Starts no session. The row lock is released on return, so the caller must
    lock the user again and check that the identity is still linked before it
    issues tokens.

    Args:
        db: Database session; committed here, or rolled back on rejection.
        profile: What the provider reported about the person.
        language: Interface language, used for a new account.

    Returns:
        SignInResult: The account and what changed.

    Raises:
        OAuthRejected: If the rules refuse the sign-in, or another request
            changed the same account or identity at the same time.
    """
    with _one_transaction(db):
        identity = _find_identity(db, profile)
        if identity is not None:
            user = _sign_in_linked(db, profile, identity.user_id)
            return SignInResult(
                user=user, created=False, linked=False, removed_providers=[]
            )

        _require_verified_email(profile)
        accounts = _accounts_with_email(db, profile.email)
        if not accounts:
            user = _create_account(db, profile, language)
            return SignInResult(
                user=user, created=True, linked=False, removed_providers=[]
            )

        # Before looking at the account, so nothing about it is revealed
        if len(accounts) > 1 or not profile.authoritative:
            raise OAuthRejected(ApiMessages.AUTH_OAUTH_ACCOUNT_EXISTS)
        return _link_by_email(db, profile, accounts[0].id)


def connect_provider(db: Session, user: User, profile: ProviderProfile) -> None:
    """
    Add a provider identity to a signed-in user's account. Removes nothing.

    Args:
        db: Database session; committed here, or rolled back on rejection.
        user: The account that asked to connect, loaded before this call.
        profile: What the provider reported about the person.

    Raises:
        OAuthRejected: If the rules refuse the connection, or the account's
            sessions were ended or the identity was taken while connecting.
    """
    with _one_transaction(db):
        _require_verified_email(profile)

        # Read before the lock reloads the row. A password reset or first proof
        # in between ends the session that asked for this connection.
        session_version = user.session_version
        account = lock_user(db, user.id)
        if account is None or account.session_version != session_version:
            raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
        _require_active(account)

        identity = _find_identity(db, profile)
        if identity is not None and identity.user_id != account.id:
            raise OAuthRejected(ApiMessages.USER_IDENTITY_TAKEN)
        if _has_provider(db, account.id, profile.provider):
            raise OAuthRejected(ApiMessages.USER_PROVIDER_ALREADY_CONNECTED)

        account.oauth_accounts.append(_new_identity(profile))
        if _proves_email_of(profile, account):
            mark_email_proven(account)


def disconnect_provider(db: Session, user: User, provider: OAuthProvider) -> None:
    """
    Remove a provider identity from an account that keeps another way in.

    Another way in is a password, or an identity of a different provider that
    is switched on: one without keys cannot sign anyone in. The rule is checked
    under the row lock, so a password that was removed meanwhile counts as gone.

    Args:
        db: Database session; committed here, or rolled back on rejection.
        user: The account that asked, loaded before this call.
        provider: The provider to disconnect.

    Raises:
        OAuthRejected: If the provider is not connected, or it is the only way
            left to sign in.
    """
    with _one_transaction(db):
        account = lock_user(db, user.id)
        identity = (
            None
            if account is None
            else db.query(OAuthAccount)
            .filter(
                OAuthAccount.user_id == account.id, OAuthAccount.provider == provider
            )
            .first()
        )
        if identity is None:
            raise OAuthRejected(ApiMessages.USER_PROVIDER_NOT_CONNECTED)

        other_providers = [p for p in enabled_providers() if p != provider]
        has_other_identity = bool(other_providers) and (
            db.query(OAuthAccount.id)
            .filter(
                OAuthAccount.user_id == account.id,
                OAuthAccount.provider.in_(other_providers),
            )
            .first()
            is not None
        )
        if not account.has_password and not has_other_identity:
            raise OAuthRejected(ApiMessages.USER_LAST_SIGN_IN_METHOD)

        db.delete(identity)
