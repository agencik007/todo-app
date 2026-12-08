"""
Users routes - User profile and avatar management endpoints.
"""

import logging
import secrets
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import anyio
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import get_current_verified_user
from config.database import get_db
from config.group_catalog import get_catalog_entry
from models.schemas import (
    EmailRemindersUpdate,
    OnboardingRequest,
    TimezoneUpdate,
    UserDeleteConfirm,
    UserLanguageUpdate,
    UserResponse,
)
from models.user import User
from routes.auth import _clear_refresh_cookie
from routes.groups import create_groups_for_user
from services import avatar_service
from services.auth_service import lock_user, verify_password
from services.embedder import Embedder, get_loaded_embedder
from services.reminders import on_user_timezone_changed

router = APIRouter(prefix="/users", tags=["users"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
UPLOAD_CHUNK_SIZE = 64 * 1024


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

    user = db.get(User, current_user.id)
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
    Finish the first-login onboarding by creating the chosen starter groups.

    An empty list skips the onboarding. Group names use the user's language.
    A sync route on purpose: embedding the names runs in the threadpool, off
    the event loop.

    Args:
        onboarding: Keys of the catalogue groups to create.
        current_user: Current authenticated user.
        db: Database session.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        UserResponse: The user, with onboardingCompleted set.

    Raises:
        HTTPException: 409 if the onboarding was already completed.
    """
    user = db.get(User, current_user.id)
    if user.onboarding_completed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=api_error(ApiMessages.USER_ONBOARDING_ALREADY_COMPLETED),
        )

    entries = []
    for key in dict.fromkeys(onboarding.group_keys):
        entry = get_catalog_entry(key)
        entries.append((entry.name(user.language), entry.color))

    create_groups_for_user(db, user, entries, embedder)
    user.onboarding_completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user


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

    Requires the current password. Removes the user's todos, groups and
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
