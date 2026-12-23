"""
Authentication routes - User registration, login, and password management.
"""

import logging
import os
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from slowapi.util import get_remote_address
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import get_current_active_user
from config.database import get_db
from config.rate_limit import create_limiter
from models.refresh_token import RefreshToken
from models.schemas import (
    AccountDeletionConfirm,
    PasswordReset,
    PasswordResetRequest,
    PasswordResetResponse,
    Token,
    UserCreate,
    UserResponse,
)
from models.user import User
from services import avatar_service
from services.account_proof import mark_email_proven, prove_email
from services.auth_service import (
    authenticate_user,
    end_issued_access_tokens,
    hash_one_time_token,
    hash_password,
    revoke_all_refresh_tokens_for_user,
    revoke_refresh_token,
    rotate_refresh_token,
    start_password_session,
)
from services.email_service import (
    send_finish_sign_up_email,
    send_password_reset_email,
    send_verification_email,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

limiter = create_limiter(get_remote_address)

# Constants
PASSWORD_RESET_EXPIRY_HOURS = 1
EMAIL_VERIFICATION_EXPIRY_HOURS = 24
REFRESH_COOKIE_NAME = "refresh_token"
# Scoped to /auth so the browser sends it to both /auth/refresh and
# /auth/logout (logout must see it to revoke the token server-side), but not
# to the rest of the API.
REFRESH_COOKIE_PATH = "/auth"
REFRESH_TOKEN_MAX_AGE = 86400  # 24h in seconds
# Set Secure=True in production (HTTPS). On dev HTTP localhost keep False.
SECURE_COOKIES = os.getenv("SECURE_COOKIES", "False").lower() == "true"


def _create_verification_token() -> str:
    """Create a cryptographically secure verification token."""
    return secrets.token_urlsafe(32)


def _is_abandoned_sign_up(user: User) -> bool:
    """Whether an account is unverified and has no verification link still valid."""
    expires_at = user.email_verification_expires_at
    return not user.is_verified and (
        expires_at is None or expires_at <= datetime.now(UTC)
    )


def _issue_password_reset_token(db: Session, user: User) -> str:
    """Store a new password reset token for the user and return the raw value."""
    raw_token = secrets.token_urlsafe(32)
    user.password_reset_token = hash_one_time_token(raw_token)
    user.password_reset_expires_at = datetime.now(UTC) + timedelta(
        hours=PASSWORD_RESET_EXPIRY_HOURS
    )
    db.commit()
    return raw_token


def _send_finish_sign_up_link(db: Session, user: User) -> None:
    """
    Email an unverified account a link to set a password and verify itself.

    Nothing is sent while an earlier link is still valid: registration allows
    far more attempts than forgot-password, so it would otherwise flood the
    mailbox and keep invalidating the link the owner is about to use.
    """
    expires_at = user.password_reset_expires_at
    if expires_at is not None and expires_at > datetime.now(UTC):
        return
    token = _issue_password_reset_token(db, user)
    try:
        send_finish_sign_up_email(
            user.email, token, PASSWORD_RESET_EXPIRY_HOURS, language=user.language
        )
    except Exception:
        logger.exception("Error sending finish sign-up email")


def _invalid_credentials() -> HTTPException:
    """The answer to a sign-in with a wrong email or password."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=api_error(ApiMessages.AUTH_INVALID_CREDENTIALS),
        headers={"WWW-Authenticate": "Bearer"},
    )


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Set the HttpOnly refresh token cookie on the response."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
        max_age=REFRESH_TOKEN_MAX_AGE,
    )


def _clear_refresh_cookie(response: Response) -> None:
    """Clear the refresh token cookie (logout / invalid token)."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="strict",
    )


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
@limiter.limit("5/minute")
def register(request: Request, user_data: UserCreate, db: Session = Depends(get_db)):
    """
    Register a new user.

    Args:
        request: FastAPI request object (for rate limiting).
        user_data: User registration data.
        db: Database session.

    Returns:
        UserResponse: The created user.

    Raises:
        HTTPException: If email is already registered.
    """
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user is not None:
        if not _is_abandoned_sign_up(existing_user):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=api_error(ApiMessages.AUTH_EMAIL_ALREADY_REGISTERED),
            )
        # Nobody proved this mailbox and its link has expired. Refusing would
        # lock the owner out for good, and storing the new password would let
        # a stranger choose it, so only the mailbox gets a link to set one.
        _send_finish_sign_up_link(db, existing_user)
        # Answer from the request alone: the caller has not proved the mailbox,
        # so nothing about the stored account may leak.
        now = datetime.now(UTC)
        return UserResponse(
            id=0,
            email=user_data.email,
            language=user_data.language,
            is_active=True,
            is_verified=False,
            created_at=now,
            updated_at=now,
            message=ApiMessages.AUTH_REGISTER_SUCCESS.value,
        )

    # Create new user with verification token
    verification_token = _create_verification_token()
    new_user = User(
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        is_active=True,
        is_verified=False,
        language=user_data.language,
        email_verification_token=hash_one_time_token(verification_token),
        email_verification_expires_at=datetime.now(UTC)
        + timedelta(hours=EMAIL_VERIFICATION_EXPIRY_HOURS),
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Send verification email (non-blocking)
    try:
        send_verification_email(
            user_data.email,
            verification_token,
            EMAIL_VERIFICATION_EXPIRY_HOURS,
            language=new_user.language,
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Failed to send verification email")

    new_user.message = ApiMessages.AUTH_REGISTER_SUCCESS.value
    return new_user


@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
async def login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Login endpoint - accepts both form data and JSON.

    Supports two formats:
    - **Form data**: `username` (email) and `password` fields (OAuth2 standard)
    - **JSON body**: `{"email": "...", "password": "..."}` (frontend-friendly)

    The refresh token is returned as an HttpOnly cookie; the access token is
    returned in the response body.

    Args:
        request: FastAPI request object.
        response: FastAPI response object (used to set the refresh cookie).
        db: Database session.

    Returns:
        Token: Access token (refresh token is in Set-Cookie header).

    Raises:
        HTTPException: If credentials are invalid or user is inactive.
    """
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        # Parse JSON body
        try:
            body = await request.json()
            email = body.get("email", "")
            password = body.get("password", "")
        except (ValueError, AttributeError):
            # Malformed JSON (ValueError) or a JSON value that isn't an object
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=api_error(ApiMessages.AUTH_INVALID_JSON_BODY),
            )
    else:
        # Parse form data
        try:
            form = await request.form()
            email = form.get("username", "")  # OAuth2 uses 'username' field
            password = form.get("password", "")
        except Exception:  # noqa: BLE001 - any parser failure is a bad request
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=api_error(ApiMessages.AUTH_INVALID_FORM_DATA),
            )

    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=api_error(ApiMessages.AUTH_EMAIL_PASSWORD_REQUIRED),
        )

    user = await run_in_threadpool(authenticate_user, db, email, password)

    if not user:
        raise _invalid_credentials()

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=api_error(ApiMessages.AUTH_INACTIVE_USER),
        )

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=api_error(ApiMessages.AUTH_EMAIL_NOT_VERIFIED),
        )

    # Off the event loop: it may have to wait for a reset of this account
    tokens = await run_in_threadpool(
        start_password_session, db, user.id, user.hashed_password
    )
    if tokens is None:
        raise _invalid_credentials()

    refresh_token, access_token = tokens
    _set_refresh_cookie(response, refresh_token)
    return Token(
        access_token=access_token,
        message=ApiMessages.AUTH_LOGIN_SUCCESS.value,
    )


@router.post("/refresh", response_model=Token)
def refresh_access_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Refresh access token using the HttpOnly refresh token cookie.

    Reads the refresh token from the cookie (never from the body).
    On success, issues a new access token in the body and rotates
    the refresh token cookie. If the presented token was already rotated
    away (reuse - a sign of theft), the whole session family is revoked
    and the client must log in again.

    Args:
        request: FastAPI request object (cookie is read from here).
        response: FastAPI response object (used to set the new refresh cookie).
        db: Database session.

    Returns:
        Token: New access token (new refresh token is in Set-Cookie header).

    Raises:
        HTTPException: If the refresh token cookie is missing, invalid,
            expired, or reused.
    """
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)

    if not raw_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=api_error(ApiMessages.AUTH_INVALID_REFRESH_TOKEN),
            headers={"WWW-Authenticate": "Bearer"},
        )

    result = rotate_refresh_token(db, raw_refresh_token)

    if result is None:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=api_error(ApiMessages.AUTH_INVALID_REFRESH_TOKEN),
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_raw_token, access_token = result

    _set_refresh_cookie(response, new_raw_token)
    return Token(access_token=access_token)


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """
    Health check that also exercises the database.

    Lives under /auth because the reverse proxy routes that prefix to the
    backend, so the deploy smoke test can call it on the public URL. Loading
    a user row fails when the database is unreachable or the users table no
    longer matches the model.

    Returns:
        dict: {"status": "healthy"}, or 503 when the database query fails.
    """
    try:
        db.query(User).limit(1).all()
    except SQLAlchemyError:
        logger.exception("Health check: database query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=api_error(ApiMessages.HEALTH_DATABASE_UNAVAILABLE),
        )
    return {"status": "healthy"}


@router.get("/me", response_model=UserResponse)
def get_current_user_info(current_user: User = Depends(get_current_active_user)):
    """
    Get current user information.

    Args:
        current_user: Current authenticated user.

    Returns:
        UserResponse: Current user's profile information.
    """
    return current_user


@router.post("/forgot-password")
@limiter.limit("3/hour")
def forgot_password(
    request: Request, reset_request: PasswordResetRequest, db: Session = Depends(get_db)
):
    """
    Request password reset.

    Always returns success to prevent email enumeration attacks.

    Args:
        request: FastAPI request object (for rate limiting).
        reset_request: Password reset request with email.
        db: Database session.

    Returns:
        dict: Generic success message.
    """
    user = db.query(User).filter(User.email == reset_request.email).first()

    if user:
        raw_reset_token = _issue_password_reset_token(db, user)

        # Send reset email
        try:
            send_password_reset_email(
                user.email,
                raw_reset_token,
                PASSWORD_RESET_EXPIRY_HOURS,
                language=user.language,
            )
        except Exception:
            logger.exception("Error sending password reset email")

    return api_success(ApiMessages.AUTH_PASSWORD_RESET_SENT)


@router.post("/reset-password")
@limiter.limit("5/hour")
def reset_password(
    request: Request, reset_data: PasswordReset, db: Session = Depends(get_db)
) -> PasswordResetResponse:
    """
    Reset password with token.

    On an account whose email was not proven yet this is the first proof, so
    the sign-in methods added before it are removed.

    Args:
        request: FastAPI request object (for rate limiting).
        reset_data: Reset data with token and new password.
        db: Database session.

    Returns:
        PasswordResetResponse: Success message and disconnected providers.

    Raises:
        HTTPException: If token is invalid or expired.
    """
    token_hash = hash_one_time_token(reset_data.token)
    # Hashed up front: bcrypt is slow, and logins and refreshes of this account
    # wait while the row below is locked.
    new_password_hash = hash_password(reset_data.new_password)

    # Find user with valid reset token. The row stays locked until the commit,
    # so no login or refresh can start a session this reset would miss.
    user = (
        db.query(User)
        .filter(
            User.password_reset_token == token_hash,
            User.password_reset_expires_at > datetime.now(UTC),
        )
        .with_for_update()
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.AUTH_INVALID_RESET_TOKEN),
        )

    # Update password and clear reset token
    user.hashed_password = new_password_hash
    removed_providers = prove_email(db, user, keep_password=True)
    user.password_reset_token = None
    user.password_reset_expires_at = None
    # The reset link reached the mailbox, which proves the address too.
    # Without this an unverified account whose link expired could never log in.
    user.is_verified = True
    user.email_verification_token = None
    user.email_verification_expires_at = None
    end_issued_access_tokens(user)

    # Invalidate any existing sessions - a password reset should log out
    # every device, including whoever might have compromised the account.
    # This is the only commit: the new password, the proof and the logout
    # take effect together or not at all.
    revoke_all_refresh_tokens_for_user(db, user.id)

    return PasswordResetResponse(
        message=ApiMessages.AUTH_PASSWORD_RESET_SUCCESS.value,
        removed_providers=removed_providers,
    )


# A sync route on purpose: the wait for the user lock must run off the event loop.
@router.post("/confirm-account-deletion")
@limiter.limit("5/hour")
def confirm_account_deletion(
    request: Request,
    response: Response,
    confirm: AccountDeletionConfirm,
    db: Session = Depends(get_db),
):
    """
    Delete an account with the token from its deletion email.

    Needs no sign-in: the link works in any browser. The token works once and
    only for an account that still has no password. Removes the account's
    data and uploads. The refresh cookie is cleared only if it belongs to the
    deleted account, so someone else's session in this browser survives.

    Args:
        request: FastAPI request object (cookie is read from here).
        response: FastAPI response object (used to clear the refresh cookie).
        confirm: The token from the email.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: If the token is unknown, expired or used, or the
            account has a password by now.
    """
    # One locked query, as in reset_password: a login or refresh of this
    # account waits until the deletion is committed.
    user = (
        db.query(User)
        .filter(
            User.account_deletion_token == hash_one_time_token(confirm.token),
            User.account_deletion_expires_at > datetime.now(UTC),
        )
        .with_for_update()
        .first()
    )
    # A password set after the request must not leave a live deletion link
    if user is None or user.has_password:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.USER_INVALID_DELETION_TOKEN),
        )

    # Looked up before the deletion takes the refresh tokens with it
    user_id = user.id
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    own_session = (
        raw_refresh_token is not None
        and db.query(RefreshToken.id)
        .filter(
            RefreshToken.token_hash == hash_one_time_token(raw_refresh_token),
            RefreshToken.user_id == user_id,
        )
        .first()
        is not None
    )

    db.delete(user)
    db.commit()
    avatar_service.remove_user_uploads(user_id)

    if own_session:
        _clear_refresh_cookie(response)
    return api_success(ApiMessages.USER_ACCOUNT_DELETED)


@router.get("/verify-email/{token}", response_model=dict)
def verify_email(token: str, db: Session = Depends(get_db)):
    """
    Verify email with token.
    """
    token_hash = hash_one_time_token(token)

    user = (
        db.query(User)
        .filter(
            User.email_verification_token == token_hash,
            User.email_verification_expires_at > datetime.now(UTC),
        )
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.AUTH_INVALID_VERIFICATION_TOKEN),
        )

    user.is_verified = True
    user.email_verification_token = None
    user.email_verification_expires_at = None
    # Not prove_email: this link keeps the password the account signed up with
    mark_email_proven(user)
    db.commit()

    return api_success(ApiMessages.AUTH_EMAIL_VERIFIED_SUCCESS)


@router.post("/resend-verification")
@limiter.limit("3/hour")
def resend_verification(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """
    Resend verification email to current user.

    Args:
        request: FastAPI request object (for rate limiting).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.
    """
    if current_user.is_verified:
        return api_success(ApiMessages.AUTH_EMAIL_ALREADY_VERIFIED)

    token = _create_verification_token()
    current_user.email_verification_token = hash_one_time_token(token)
    current_user.email_verification_expires_at = datetime.now(UTC) + timedelta(
        hours=EMAIL_VERIFICATION_EXPIRY_HOURS
    )
    db.commit()

    try:
        send_verification_email(
            current_user.email,
            token,
            EMAIL_VERIFICATION_EXPIRY_HOURS,
            language=current_user.language,
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Failed to send verification email")

    return api_success(ApiMessages.AUTH_VERIFICATION_EMAIL_SENT)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """
    Logout endpoint.

    Revokes the current refresh token server-side (not just clearing the
    cookie, so a copied/stolen cookie can't keep refreshing access tokens
    after logout) and clears the HttpOnly cookie. A provider connection that
    was started but not finished is dropped too. The client is responsible
    for discarding the in-memory access token.

    Args:
        request: FastAPI request object (cookie is read from here).
        response: FastAPI response object (used to clear the refresh cookie).
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.
    """
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh_token:
        revoke_refresh_token(db, raw_refresh_token)

    _clear_refresh_cookie(response)
    # The OAuth flow cookie: a pending connection must not complete after this
    request.session.clear()
    return api_success(ApiMessages.AUTH_LOGOUT_SUCCESS)
