"""
Authentication service - Password hashing and JWT token management.
"""

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.refresh_token import RefreshToken
from models.user import User

# Password hashing configuration
BCRYPT_ROUNDS = 12

# JWT Configuration
MIN_SECRET_KEY_LENGTH = 32
INSECURE_SECRET_KEYS = {
    "your-secret-key-here-change-in-production",
    "your-secret-key-here",
    "your-super-secret-key-change-in-production",
    "your_secret_key",
    "changeme",
    "change_me_generate_with_openssl_rand_hex_32",
}

SECRET_KEY = os.getenv("SECRET_KEY")
if (
    not SECRET_KEY
    or SECRET_KEY.strip().lower() in INSECURE_SECRET_KEYS
    or len(SECRET_KEY) < MIN_SECRET_KEY_LENGTH
):
    raise ValueError(
        "No secure SECRET_KEY set for application. "
        f"Please set a SECRET_KEY of at least {MIN_SECRET_KEY_LENGTH} random "
        "characters in environment variables (e.g. `openssl rand -hex 32`)."
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_HOURS = 24


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash.

    Args:
        plain_password: The plain text password to verify.
        hashed_password: The bcrypt hashed password.

    Returns:
        bool: True if password matches, False otherwise.
    """
    try:
        if isinstance(plain_password, str):
            plain_password = plain_password.encode("utf-8")
        if isinstance(hashed_password, str):
            hashed_password = hashed_password.encode("utf-8")

        return bcrypt.checkpw(plain_password, hashed_password)
    except (TypeError, ValueError):
        # Missing or malformed hash (e.g. "Invalid salt")
        return False


def hash_password(password: str) -> str:
    """
    Hash a password using bcrypt.

    Args:
        password: The plain text password to hash.

    Returns:
        str: The bcrypt hashed password.
    """
    if isinstance(password, str):
        password = password.encode("utf-8")

    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    hashed = bcrypt.hashpw(password, salt)

    return hashed.decode("utf-8")


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    Create a JWT access token.

    Args:
        data: Dictionary containing token payload (must include 'sub').
        expires_delta: Optional custom expiration time.

    Returns:
        str: Encoded JWT token.
    """
    to_encode = data.copy()

    # Ensure 'sub' is a string (JWT spec requirement)
    if "sub" in to_encode and not isinstance(to_encode["sub"], str):
        to_encode["sub"] = str(to_encode["sub"])

    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": int(expire.timestamp()), "type": "access"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def end_issued_access_tokens(user: User) -> None:
    """
    Make every access token the user holds so far invalid. Does not commit.

    Args:
        user: The account whose tokens should stop working.
    """
    # Incremented by the database: adding to a value loaded earlier could
    # write the number that is already current and end nothing.
    user.session_version = User.session_version + 1


def create_user_access_token(user: User) -> str:
    """
    Create the access token for a signed-in user.

    Args:
        user: The user, loaded recently enough that session_version is current.

    Returns:
        str: Encoded JWT token.
    """
    return create_access_token(
        data={
            "sub": user.id,
            "email": user.email,
            "session_version": user.session_version,
        }
    )


def lock_user(db: Session, user_id: int) -> User | None:
    """
    Lock the user's row until the transaction ends and load its current state.

    Taken to start a session (start_password_session, start_provider_session),
    to rotate one, including the revocation on reuse (rotate_refresh_token), to
    delete the account, and by the provider sign-in, connection and
    disconnection rules (services/oauth_identity.py), so none of these can act on a password or a
    token that another is about to change.

    Password reset, deletion by emailed link and the first proof
    (account_proof.prove_email) lock the same row with a FOR UPDATE of their own. Logout takes no lock: it revokes a
    single refresh token.

    The caller must commit or roll back before returning: the login route may
    be waiting for the lock.

    Args:
        db: Database session. Pending changes to the user would be lost.
        user_id: ID of the user.

    Returns:
        User | None: The user as stored now, or None if it no longer exists.
    """
    return (
        db.query(User)
        .filter(User.id == user_id)
        .with_for_update()
        .populate_existing()
        .first()
    )


def _add_refresh_token(db: Session, user_id: int, family_id: str | None = None) -> str:
    """Add a new refresh token to the session, without committing."""
    raw_token = secrets.token_urlsafe(32)
    record = RefreshToken(
        user_id=user_id,
        token_hash=hash_one_time_token(raw_token),
        family_id=family_id or secrets.token_urlsafe(16),
        expires_at=datetime.now(UTC) + timedelta(hours=REFRESH_TOKEN_EXPIRE_HOURS),
    )
    db.add(record)
    return raw_token


def issue_refresh_token(db: Session, user_id: int, family_id: str | None = None) -> str:
    """
    Issue a new server-side refresh token and return its raw value.

    Only the raw token's hash is stored; the raw value is sent to the client
    as an HttpOnly cookie and never persisted in plain text. If family_id is
    given, the new token continues that rotation chain (used when rotating
    on refresh); otherwise a new chain is started (e.g. on login).

    Args:
        db: Database session.
        user_id: ID of the user the token belongs to.
        family_id: Rotation family to continue, or None to start a new one.

    Returns:
        str: The raw refresh token.
    """
    raw_token = _add_refresh_token(db, user_id, family_id)
    db.commit()
    return raw_token


def start_password_session(
    db: Session, user_id: int, verified_hash: str
) -> tuple[str, str] | None:
    """
    Start a session for a password that has just been verified.

    A reset can finish between the verification and this call, so the hash is
    checked again under the user lock.

    Args:
        db: Database session.
        user_id: ID of the user who signed in.
        verified_hash: The password hash the password was verified against.

    Returns:
        tuple[str, str] | None: (raw refresh token, access token), or None if
        the account's password is no longer the verified one.
    """
    user = lock_user(db, user_id)
    if user is None or user.hashed_password != verified_hash:
        db.rollback()
        return None

    raw_token = _add_refresh_token(db, user.id)
    # Built before the commit releases the lock: read afterwards, the session
    # version could already be the one a reset has just set.
    access_token = create_user_access_token(user)
    db.commit()
    return raw_token, access_token


def start_provider_session(
    db: Session, user_id: int, provider: OAuthProvider, subject: str
) -> str | None:
    """
    Start a session for a provider identity that has just signed in.

    The sign-in rules release the user lock when they finish, so the identity
    can be removed or the account deactivated before this call. Both are
    checked again under the lock.

    Args:
        db: Database session.
        user_id: ID of the user the rules signed in.
        provider: Provider of the identity.
        subject: The provider's identifier of the person.

    Returns:
        str | None: The raw refresh token, or None if the identity no longer
        belongs to this user or the account is inactive or gone.
    """
    user = lock_user(db, user_id)
    linked = (
        db.query(OAuthAccount.id)
        .filter(
            OAuthAccount.user_id == user_id,
            OAuthAccount.provider == provider,
            OAuthAccount.subject == subject,
        )
        .first()
    )
    if user is None or not user.is_active or linked is None:
        db.rollback()
        return None

    raw_token = _add_refresh_token(db, user.id)
    db.commit()
    return raw_token


def _has_active_token(db: Session, family_id: str) -> bool:
    """Whether a rotation family still has a token that can be used."""
    return (
        db.query(RefreshToken.id)
        .filter(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.now(UTC),
        )
        .first()
        is not None
    )


def rotate_refresh_token(db: Session, raw_token: str) -> tuple[str, str] | None:
    """
    Validate a raw refresh token against the database and rotate it.

    On success, the presented token is revoked and a replacement is issued
    in the same rotation family, in one transaction under the user lock. If a
    token that was already rotated away is presented again, the entire family
    is revoked instead - that can only happen if the token was stolen and used
    by two parties, so every session descended from it is killed and the
    legitimate holder must log in again. If that revoked a token still in use,
    the user's access tokens end too, as one of them may be the thief's; other
    sessions get new ones by refreshing. A family that had already ended
    (logout, reset, an earlier replay) leaves the access tokens alone.

    A token can also be revoked while this call waits for the lock. If its
    family still has an active token, a parallel request with the same cookie
    rotated it, and this one gets a token too. Otherwise the family was ended
    meanwhile (reset, first proof, logout, reuse) and this call is refused.

    Args:
        db: Database session.
        raw_token: The raw refresh token from the client's cookie.

    Returns:
        tuple[str, str] | None: (new raw refresh token, access token) on
        success, None if the token is invalid, expired, inactive, or reused.
    """
    record = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == hash_one_time_token(raw_token))
        .first()
    )
    if record is None:
        return None

    already_revoked = record.revoked_at is not None
    user = lock_user(db, record.user_id)
    if user is None:
        db.rollback()
        return None
    db.refresh(record)  # it may have changed while we waited for the lock
    now = datetime.now(UTC)

    if already_revoked:
        # Reuse of an already-rotated-away token: likely theft. Kill the
        # whole family so the legitimate holder is forced to re-authenticate.
        revoked = (
            db.query(RefreshToken)
            .filter(
                RefreshToken.family_id == record.family_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .update({RefreshToken.revoked_at: now}, synchronize_session=False)
        )
        # Nothing revoked: the session was over, and replaying its cookie must
        # not disturb the user's other devices
        if revoked:
            end_issued_access_tokens(user)
        db.commit()
        return None

    revoked_while_waiting = record.revoked_at is not None
    if (
        record.expires_at < now
        or not user.is_active
        or (revoked_while_waiting and not _has_active_token(db, record.family_id))
    ):
        db.rollback()
        return None

    if not revoked_while_waiting:
        record.revoked_at = now
    new_raw_token = _add_refresh_token(db, user.id, family_id=record.family_id)
    # Read under the lock, for the same reason as in start_password_session
    access_token = create_user_access_token(user)
    db.commit()
    return new_raw_token, access_token


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    """
    Revoke a single refresh token (used on logout).

    Args:
        db: Database session.
        raw_token: The raw refresh token to revoke.
    """
    db.query(RefreshToken).filter(
        RefreshToken.token_hash == hash_one_time_token(raw_token),
        RefreshToken.revoked_at.is_(None),
    ).update(
        {RefreshToken.revoked_at: datetime.now(UTC)},
        synchronize_session=False,
    )
    db.commit()


def revoke_active_refresh_tokens(db: Session, user_id: int) -> None:
    """
    Revoke every active refresh token for a user, without committing.

    For callers whose transaction has more to do; otherwise use
    revoke_all_refresh_tokens_for_user.

    Args:
        db: Database session.
        user_id: ID of the user whose sessions should be invalidated.
    """
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: datetime.now(UTC)})


def revoke_all_refresh_tokens_for_user(db: Session, user_id: int) -> None:
    """
    Revoke every active refresh token for a user (e.g. after a password change).

    Commits, together with any other pending change in the session.

    Args:
        db: Database session.
        user_id: ID of the user whose sessions should be invalidated.
    """
    revoke_active_refresh_tokens(db, user_id)
    db.commit()


def hash_one_time_token(token: str) -> str:
    """
    Hash one-time token for secure storage in database.

    Args:
        token: Raw token sent to user.

    Returns:
        str: SHA-256 hash of the token.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token(token: str, token_type: str = "access") -> dict | None:
    """
    Verify and decode a JWT token.

    Args:
        token: The JWT token to verify.
        token_type: Expected token type ('access' or 'refresh').

    Returns:
        Optional[dict]: Token payload if valid, None otherwise.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        if payload.get("type") != token_type:
            return None

        return payload
    except JWTError:
        return None


# Precomputed hash of a random value. Used to keep authenticate_user's timing
# constant when the email doesn't exist or the account has no password, so
# response latency can't be used to enumerate registered accounts.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """
    Authenticate a user by email and password.

    Args:
        db: Database session.
        email: User's email address.
        password: User's plain text password.

    Returns:
        Optional[User]: The user if authentication succeeds, None otherwise.
    """
    user = db.query(User).filter(User.email == email).first()
    has_password = user is not None and user.has_password
    hashed_password = user.hashed_password if has_password else _DUMMY_PASSWORD_HASH
    password_ok = verify_password(password, hashed_password)
    if not has_password or not password_ok:
        return None
    return user
