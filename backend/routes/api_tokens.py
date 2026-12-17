"""
API token routes - personal access tokens for scripts and integrations.

Only a signed-in user manages tokens: these routes use
get_current_verified_user, which rejects API tokens, so a token can neither
create nor see other tokens.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import get_current_verified_user
from config.database import get_db
from config.rate_limit import create_limiter
from models.schemas import ApiToken, ApiTokenCreate, ApiTokenCreated
from models.user import User
from routes.todo import suggestion_rate_limit_key
from services.api_tokens import (
    ApiTokenRejected,
    create_api_token,
    delete_api_token,
    list_api_tokens,
)

router = APIRouter(prefix="/users/me/api-tokens", tags=["api-tokens"])

# Counted per user, like the other account routes
limiter = create_limiter(suggestion_rate_limit_key)

REJECTION_STATUS = {
    ApiMessages.API_TOKEN_SESSION_ENDED: status.HTTP_401_UNAUTHORIZED,
    ApiMessages.API_TOKEN_LIMIT_REACHED: status.HTTP_400_BAD_REQUEST,
}


@router.get("", response_model=list[ApiToken])
def get_api_tokens(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[ApiToken]:
    """
    List the current user's API tokens that still work, newest first.

    Args:
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        list[ApiToken]: The tokens, without their values.
    """
    return list_api_tokens(db, current_user)


# A sync route on purpose: it waits for the user lock off the event loop.
@router.post("", response_model=ApiTokenCreated, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/hour")
def create_token(
    request: Request,
    token_data: ApiTokenCreate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ApiTokenCreated:
    """
    Create an API token. Its value is in this response only.

    Args:
        request: FastAPI request object (for rate limiting).
        token_data: Name, scopes and lifetime of the token.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        ApiTokenCreated: The token with its value.

    Raises:
        HTTPException: 400 if the user has too many tokens, 401 if the user's
            sessions ended while the request was handled.
    """
    try:
        token, raw_token = create_api_token(
            db,
            current_user.id,
            seen_session_version=current_user.session_version,
            name=token_data.name,
            scopes=token_data.scopes,
            expires_in_days=token_data.expires_in_days,
        )
    except ApiTokenRejected as rejected:
        raise HTTPException(
            status_code=REJECTION_STATUS[rejected.code],
            detail=api_error(rejected.code),
        )
    return ApiTokenCreated.model_validate(
        {
            **ApiToken.model_validate(token).model_dump(),
            "token": raw_token,
            "message": ApiMessages.API_TOKEN_CREATED_SUCCESS.value,
        }
    )


@router.delete("/{tokenId}")
def revoke_token(
    tokenId: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
):
    """
    Revoke one of the current user's API tokens; it stops working at once.

    Args:
        tokenId: ID of the token.
        current_user: Current authenticated user.
        db: Database session.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: 404 if the user has no token with that ID.
    """
    if not delete_api_token(db, current_user, tokenId):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.API_TOKEN_NOT_FOUND),
        )
    return api_success(ApiMessages.API_TOKEN_DELETED_SUCCESS)
