"""
Authentication configuration - OAuth2 scheme and user dependencies.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error
from config.database import get_db
from models.api_token import ApiTokenScope
from models.user import User
from services.api_tokens import find_api_token_user, is_api_token
from services.auth_service import lock_user, verify_token

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user from JWT token.

    Args:
        token: JWT access token from request header.
        db: Database session.

    Returns:
        User: The authenticated user.

    Raises:
        HTTPException: If token is invalid or user not found.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = verify_token(token, token_type="access")
    if payload is None:
        raise credentials_exception

    # JWT "sub" is a string; compare as int, or Postgres rejects the query
    # (integer = varchar) once parameters are bound server-side (psycopg 3).
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception

    # A password reset or the first proof of the mailbox ends earlier tokens.
    # Tokens issued before the claim existed count as version 0.
    if payload.get("session_version", 0) != user.session_version:
        raise credentials_exception

    return user


def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Get current active user.

    Args:
        current_user: User from get_current_user dependency.

    Returns:
        User: The active user.

    Raises:
        HTTPException: If user is inactive.
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user"
        )
    return current_user


def get_current_verified_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """
    Get current verified user.

    Args:
        current_user: User from get_current_active_user dependency.

    Returns:
        User: The verified user.

    Raises:
        HTTPException: If user email is not verified.
    """
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified"
        )
    return current_user


def lock_current_user(db: Session, current_user: User) -> User:
    """Serialize writes using fresh account state, including the timezone."""
    version = current_user.session_version
    user = lock_user(db, current_user.id)
    if user is None or user.session_version != version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=api_error(ApiMessages.AUTH_INVALID_CREDENTIALS),
        )
    return get_current_verified_user(get_current_active_user(user))


class VerifiedUserOrApiToken:
    """
    Dependency for routes that scripts and integrations may call.

    Accepts what get_current_verified_user accepts, and also an API token
    (``Authorization: Bearer tda_...``) that has the given scope. Every other
    route keeps using get_current_verified_user, which rejects API tokens: a
    token can never reach account settings, sessions or other tokens.
    """

    def __init__(self, scope: ApiTokenScope) -> None:
        self.scope = scope

    def __call__(
        self, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
    ) -> User:
        """
        Resolve the user behind the bearer token.

        Raises:
            HTTPException: 401 if the token is invalid, 403 if the user is
                inactive or unverified or the API token lacks the scope.
        """
        if not is_api_token(token):
            user = get_current_user(token, db)
            return get_current_verified_user(get_current_active_user(user))

        found = find_api_token_user(db, token)
        if found is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        api_token, user = found
        user = get_current_verified_user(get_current_active_user(user))
        if self.scope.value not in api_token.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=api_error(ApiMessages.API_TOKEN_SCOPE_MISSING),
            )
        return user


# Reading todos and categories, and writing todos
todos_reader = VerifiedUserOrApiToken(ApiTokenScope.TODOS_READ)
todos_writer = VerifiedUserOrApiToken(ApiTokenScope.TODOS_WRITE)
