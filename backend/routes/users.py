"""
Users routes - User profile and avatar management endpoints.
"""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import anyio
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import get_current_verified_user, lock_current_user
from config.category_catalog import get_catalog_entry
from config.database import get_db
from config.oauth import PROVIDER_NAMES, OAuthProvider
from config.rate_limit import create_limiter
from models.oauth_account import OAuthAccount
from models.schemas import (
    Connection,
    ConnectionsResponse,
    EmailRemindersUpdate,
    OnboardingRequest,
    TimezoneUpdate,
    UserDeleteConfirm,
    UserLanguageUpdate,
    UserResponse,
)
from models.user import User
from routes.auth import (
    PASSWORD_RESET_EXPIRY_HOURS,
    _clear_refresh_cookie,
    _issue_password_reset_token,
)
from routes.categories import create_categories_for_user
from routes.todo import suggestion_rate_limit_key
from services import avatar_service
from services.account_proof import linked_providers
from services.auth_service import hash_one_time_token, lock_user, verify_password
from services.email_service import send_account_deletion_email, send_set_password_email
from services.embedder import Embedder, get_loaded_embedder
from services.oauth_identity import OAuthRejected, disconnect_provider
from services.reminders import on_user_timezone_changed

router = APIRouter(prefix="/users", tags=["users"])
logger = logging.getLogger(__name__)

# Both limited routes send an email for the signed-in user: count per user, not
# per IP, so a shared network neither shares nor multiplies the three requests.
limiter = create_limiter(suggestion_rate_limit_key)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
UPLOAD_CHUNK_SIZE = 64 * 1024
ACCOUNT_DELETION_EXPIRY_HOURS = 1

# What the rules for disconnecting answer with
DISCONNECT_REFUSALS = {
    ApiMessages.USER_PROVIDER_NOT_CONNECTED: status.HTTP_404_NOT_FOUND,
    ApiMessages.USER_LAST_SIGN_IN_METHOD: status.HTTP_400_BAD_REQUEST,
}


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Upload user avatar image.

    Streams the upload to a temporary file in chunks, enforcing the size
    limit as it goes instead of buffering the whole file in memory first,
    then identifies the real image format from its magic bytes - the
    client-supplied Content-Type and filename are only used for the cheap
    early rejection, not for the final saved extension.

    Args:
        file: Image file to upload.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: URL of the uploaded avatar.

    Raises:
        HTTPException: If the file isn't a recognized image, is too large,
            or the upload fails.
    """
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.USER_AVATAR_INVALID_TYPE),
        )

    user_dir = avatar_service.UPLOAD_DIR / str(current_user.id)
    user_dir.mkdir(parents=True, exist_ok=True)

    # Hardcoded 'avatar' name (not the client's filename) prevents path
    # traversal; the random suffix keeps concurrent uploads from colliding.
    temp_path = user_dir / f".avatar-upload-{secrets.token_hex(8)}.tmp"

    prefix = b""
    total_size = 0
    try:
        async with await anyio.open_file(temp_path, "wb") as buffer:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_size += len(chunk)
                if total_size > avatar_service.MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=api_error(ApiMessages.USER_AVATAR_TOO_LARGE),
                    )
                if len(prefix) < avatar_service.MAX_SIGNATURE_BYTES:
                    prefix += chunk
                await buffer.write(chunk)
    except HTTPException:
        temp_path.unlink(missing_ok=True)
        raise
    except Exception:
        temp_path.unlink(missing_ok=True)
        logger.exception("Error saving avatar file")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=api_error(ApiMessages.USER_AVATAR_SAVE_ERROR),
        )

    extension = avatar_service.sniff_image_extension(prefix)
    if extension is None:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.USER_AVATAR_INVALID_EXTENSION),
        )

    avatar_url = avatar_service.store_avatar(current_user.id, temp_path, extension)

    # Now that the new file is in place, remove the previous one (if any).
    if current_user.avatar_url:
        old_path = user_dir / Path(current_user.avatar_url).name
        if old_path.name != Path(avatar_url).name:
            old_path.unlink(missing_ok=True)

    current_user.avatar_url = avatar_url
    db.commit()
    db.refresh(current_user)

    return {"avatarUrl": avatar_url}


@router.delete("/me/avatar")
async def delete_avatar(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Delete user avatar.

    Args:
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.
    """
    if current_user.avatar_url:
        # Continue to clear DB even if file delete fails
        avatar_service.remove_user_uploads(current_user.id)

        current_user.avatar_url = None
        db.commit()
        db.refresh(current_user)

    return api_success(ApiMessages.USER_AVATAR_DELETED)


@router.put("/me/language")
async def update_language(
    language_update: UserLanguageUpdate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Update user language preference.

    Args:
        language_update: New language (en or pl).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.
    """
    current_user.language = language_update.language
    db.commit()
    db.refresh(current_user)

    return api_success(
        ApiMessages.USER_LANGUAGE_UPDATED, language=current_user.language
    )


@router.put("/me/timezone", response_model=UserResponse)
def update_timezone(
    timezone_update: TimezoneUpdate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Update the user's timezone (an IANA name such as Europe/Warsaw).

    Args:
        timezone_update: New timezone name.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        UserResponse: The updated user.

    Raises:
        HTTPException: 422 if the name is not a known timezone.
    """
    try:
        ZoneInfo(timezone_update.timezone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=api_error(ApiMessages.INVALID_TIMEZONE),
        )

    user = lock_current_user(db, current_user)
    user.timezone = timezone_update.timezone
    on_user_timezone_changed(db, user)
    db.commit()
    db.refresh(user)

    return user


@router.put("/me/email-reminders", response_model=UserResponse)
def update_email_reminders(
    reminders_update: EmailRemindersUpdate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Switch email reminders on or off for the current user.

    Args:
        reminders_update: Whether email reminders are enabled.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        UserResponse: The updated user.
    """
    user = db.get(User, current_user.id)
    user.email_reminders = reminders_update.enabled
    db.commit()
    db.refresh(user)
    return user


@router.post("/me/onboarding", response_model=UserResponse)
def complete_onboarding(
    onboarding: OnboardingRequest,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
    embedder: Embedder | None = Depends(get_loaded_embedder),
):
    """
    Finish the first-login onboarding by creating the chosen starter categories.

    An empty list skips the onboarding. Category names use the user's language.
    A sync route on purpose: embedding the names runs in the threadpool, off
    the event loop.

    Args:
        onboarding: Keys of the catalogue categories to create.
        current_user: Current authenticated user.
        db: Database session.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        UserResponse: The user, with onboardingCompleted set.

    Raises:
        HTTPException: 409 if the onboarding was already completed.
    """
    user = lock_current_user(db, current_user)
    if user.onboarding_completed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=api_error(ApiMessages.USER_ONBOARDING_ALREADY_COMPLETED),
        )

    entries = []
    for key in dict.fromkeys(onboarding.category_keys):
        entry = get_catalog_entry(key)
        entries.append((entry.name(user.language), entry.color))

    create_categories_for_user(db, user, entries, embedder)
    user.onboarding_completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user


@router.post("/me/tour", response_model=UserResponse)
def complete_tour(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Mark the guided tour as finished (or skipped).

    Idempotent: finishing it again (e.g. in a second tab) keeps the first
    timestamp and is not an error.

    Args:
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        UserResponse: The user, with tourCompleted set.
    """
    user = db.get(User, current_user.id)
    if not user.tour_completed:
        user.tour_completed_at = datetime.now(UTC)
        db.commit()
        db.refresh(user)
    return user


@router.get("/me/connections", response_model=ConnectionsResponse)
def get_connections(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    List the ways to sign in to the current user's account.

    Args:
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        ConnectionsResponse: Whether the account has a password, whether its
        email is proven, and the linked providers ordered by name. A provider
        that is switched off is listed too, so it can be removed.
    """
    user = db.get(User, current_user.id)
    identities = db.query(OAuthAccount).filter(OAuthAccount.user_id == user.id).all()
    identities.sort(key=lambda identity: identity.provider.value)
    return ConnectionsResponse(
        has_password=user.has_password,
        email_proven=user.email_proven_at is not None,
        connections=[Connection.model_validate(identity) for identity in identities],
    )


# A sync route on purpose: it waits for the user lock off the event loop.
@router.delete("/me/connections/{provider}")
def disconnect_connection(
    provider: OAuthProvider,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Disconnect a provider from the current user's account.

    Allowed only while the account keeps a password or another provider that
    is switched on.

    Args:
        provider: The provider to disconnect.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: 404 if the provider is not connected, 400 if it is the
            account's only way to sign in.
    """
    user = db.get(User, current_user.id)
    try:
        disconnect_provider(db, user, provider)
    except OAuthRejected as rejected:
        raise HTTPException(
            status_code=DISCONNECT_REFUSALS.get(
                rejected.code, status.HTTP_400_BAD_REQUEST
            ),
            detail=api_error(rejected.code),
        )
    return api_success(ApiMessages.USER_PROVIDER_DISCONNECTED)


@router.post("/me/password-setup")
@limiter.limit("3/hour")
def request_password_setup(
    request: Request,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Email the current user a link to set a password.

    For an account that has none. The link is the password reset link. When the
    account's email was never proven, setting the password is the first proof
    and disconnects every provider, which the email says.

    Args:
        request: FastAPI request object (for rate limiting).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: 400 if the account already has a password.
    """
    user = db.get(User, current_user.id)
    if user.has_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.USER_PASSWORD_ALREADY_SET),
        )

    removes = ""
    if user.email_proven_at is None:
        removes = ", ".join(PROVIDER_NAMES[p] for p in linked_providers(user))
    raw_token = _issue_password_reset_token(db, user)
    try:
        send_set_password_email(
            user.email,
            raw_token,
            PASSWORD_RESET_EXPIRY_HOURS,
            removes,
            language=user.language,
        )
    except Exception:
        logger.exception("Error sending set password email")

    return api_success(ApiMessages.USER_PASSWORD_SETUP_SENT)


@router.post("/me/deletion-request")
@limiter.limit("3/hour")
def request_account_deletion(
    request: Request,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Email the current user a link to confirm deleting the account.

    For an account without a password, which cannot confirm with one. Deletes
    nothing: only the confirmation (POST /auth/confirm-account-deletion) does.
    A new request replaces the previous link.

    Args:
        request: FastAPI request object (for rate limiting).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: 400 if the account has a password.
    """
    user = db.get(User, current_user.id)
    if user.has_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.USER_DELETE_WITH_PASSWORD),
        )

    raw_token = secrets.token_urlsafe(32)
    user.account_deletion_token = hash_one_time_token(raw_token)
    user.account_deletion_expires_at = datetime.now(UTC) + timedelta(
        hours=ACCOUNT_DELETION_EXPIRY_HOURS
    )
    db.commit()
    try:
        send_account_deletion_email(
            user.email, raw_token, ACCOUNT_DELETION_EXPIRY_HOURS, language=user.language
        )
    except Exception:
        logger.exception("Error sending account deletion email")

    return api_success(ApiMessages.USER_DELETION_EMAIL_SENT)


# A sync route on purpose: bcrypt and the wait for the user lock must run off
# the event loop. Notes like this stay out of the docstring, which is published
# as the API description.
@router.delete("/me")
def delete_account(
    confirm: UserDeleteConfirm,
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Permanently delete the current user's account.

    Requires the current password. Removes the user's todos, categories and
    refresh tokens (via cascade), their uploaded files, and clears the
    refresh cookie.

    Args:
        confirm: The user's current password.
        response: FastAPI response object (used to clear the refresh cookie).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: If the password is wrong.
    """
    user_id = current_user.id
    # Kept apart: locking reloads current_user
    verified_hash = current_user.hashed_password
    # Verified before locking: logins and refreshes would wait for bcrypt
    verified = current_user.has_password and verify_password(
        confirm.password, verified_hash
    )
    # Locked before anything is deleted, in the order rotation and password
    # reset use (user row first), so they cannot deadlock
    user = lock_user(db, user_id) if verified else None
    # A reset may have changed the password since it was verified
    if user is None or user.hashed_password != verified_hash:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=api_error(ApiMessages.USER_INVALID_PASSWORD),
        )

    db.delete(user)
    db.commit()
    avatar_service.remove_user_uploads(user_id)

    _clear_refresh_cookie(response)
    return api_success(ApiMessages.USER_ACCOUNT_DELETED)
