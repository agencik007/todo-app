"""
Social login routes - sign-in and account connection with Google and GitHub.

The callback is a navigation anyone can point a browser at. What it may do
comes only from the flow that `login` or `connect` stored in that browser's
signed `oauth_state` cookie, next to Authlib's own state. One callback uses
both up, whatever its outcome.
"""

import logging

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error
from config.auth import get_current_verified_user
from config.database import get_db
from config.oauth import PROVIDER_NAMES, OAuthProvider, enabled_providers
from config.rate_limit import create_limiter
from models.schemas import ConnectResponse, ProvidersResponse
from models.user import User
from routes.auth import _set_refresh_cookie
from services import avatar_service, email_service, oauth_providers
from services.auth_service import start_provider_session
from services.oauth_identity import (
    OAuthRejected,
    connect_provider,
    sign_in_with_provider,
)
from services.oauth_providers import ProviderProfile

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

limiter = create_limiter(get_remote_address)

SIGN_IN_RATE_LIMIT = "10/minute"
DEFAULT_RETURN_PATH = "/todos"


def safe_return_path(value: str | None) -> str:
    """
    The path to open after signing in.

    It is appended to the frontend's origin. Only a path of that origin is
    kept: no other address, no backslash (browsers read it as a slash) and no
    control characters (browsers drop some of them).
    """
    if (
        value
        and value.startswith("/")
        and not value.startswith("//")
        and "\\" not in value
        and value.isprintable()
    ):
        return value
    return DEFAULT_RETURN_PATH


def _enabled_provider(provider: OAuthProvider) -> OAuthProvider:
    """The provider of the path, if the server is configured for it."""
    if provider not in enabled_providers():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.AUTH_OAUTH_PROVIDER_UNAVAILABLE),
        )
    return provider


def _to_frontend(path: str) -> RedirectResponse:
    return RedirectResponse(
        email_service.FRONTEND_URL.rstrip("/") + path,
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _failure(flow: dict | None, code: ApiMessages) -> RedirectResponse:
    """Back to where the flow started, with the reason."""
    if flow is not None and flow["connectUserId"] is not None:
        return _to_frontend(f"{email_service.ACCOUNT_SETTINGS_PATH}&error={code.value}")
    return _to_frontend(f"/login?error={code.value}")


def _log_failure(step: str, provider: OAuthProvider, error: Exception) -> None:
    # The type only: messages and tracebacks can carry codes or tokens
    logger.warning(
        "OAuth %s for %s failed: %s", step, provider.value, type(error).__name__
    )


async def _begin(request: Request, provider: OAuthProvider, flow: dict) -> str | None:
    """
    Store the flow in this browser and get the provider's address.

    Returns None, with nothing stored, if the provider cannot be reached.
    """
    # One flow per browser: whatever was pending is dropped
    request.session.clear()
    request.session["flow"] = flow
    try:
        return await oauth_providers.start_authorization(request, provider)
    except Exception as error:  # noqa: BLE001 - never a 500 for the provider
        _log_failure("start", provider, error)
        request.session.clear()
        return None


def _notify_connected(
    background_tasks: BackgroundTasks,
    user: User,
    provider: OAuthProvider,
    removed: list[OAuthProvider],
) -> None:
    """Queue the email, always to the account's address, not the provider's."""
    background_tasks.add_task(
        email_service.send_provider_connected_email,
        user.email,
        PROVIDER_NAMES[provider],
        ", ".join(PROVIDER_NAMES[p] for p in removed),
        user.language,
    )


def _sign_in(
    db: Session,
    profile: ProviderProfile,
    language: str,
    background_tasks: BackgroundTasks,
) -> tuple[User, str, bool]:
    """
    Apply the sign-in rules and start a session. Takes row locks.

    Returns:
        tuple: (user, raw refresh token, whether the identity is new to it).
    """
    result = sign_in_with_provider(db, profile, language)
    # Queued before the session: the account was changed even if that fails
    if result.linked:
        _notify_connected(
            background_tasks, result.user, profile.provider, result.removed_providers
        )

    raw_token = start_provider_session(
        db, result.user.id, profile.provider, profile.subject
    )
    if raw_token is None:
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
    return result.user, raw_token, result.created or result.linked


def _connect(
    db: Session,
    profile: ProviderProfile,
    flow: dict,
    background_tasks: BackgroundTasks,
) -> User:
    """Add the identity to the user who asked for it. Takes row locks."""
    # Loaded now and passed on untouched: connect_provider compares its
    # session_version with the one it reads under the lock
    user = db.get(User, flow["connectUserId"])
    # A password reset or first proof since the request ends that session
    if user is None or user.session_version != flow["sessionVersion"]:
        raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
    connect_provider(db, user, profile)
    _notify_connected(background_tasks, user, profile.provider, [])
    return user


@router.get("/providers")
def list_providers() -> ProvidersResponse:
    """
    List the providers the server is configured for.

    Public: the sign-in page needs it to decide which buttons to show.
    """
    return ProvidersResponse(providers=enabled_providers())


@router.get("/{provider}/login", include_in_schema=False)
@limiter.limit(SIGN_IN_RATE_LIMIT)
async def login(
    request: Request,
    provider: OAuthProvider = Depends(_enabled_provider),
    return_url: str | None = Query(None, alias="returnUrl"),
    lang: str | None = None,
) -> RedirectResponse:
    """Send the browser to the provider to sign in."""
    flow = {
        "returnPath": safe_return_path(return_url),
        "language": "pl" if lang == "pl" else "en",
        "connectUserId": None,
    }
    url = await _begin(request, provider, flow)
    if url is None:
        return _failure(flow, ApiMessages.AUTH_OAUTH_FAILED)
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{provider}/connect")
@limiter.limit(SIGN_IN_RATE_LIMIT)
async def connect(
    request: Request,
    provider: OAuthProvider = Depends(_enabled_provider),
    current_user: User = Depends(get_current_verified_user),
) -> ConnectResponse:
    """
    Start connecting a provider to the signed-in account.

    An authenticated request, never a link: the flow is stored in the cookie of
    this browser, so only this browser can finish it. The client navigates to
    the returned address.
    """
    flow = {
        "returnPath": DEFAULT_RETURN_PATH,
        "language": current_user.language,
        "connectUserId": current_user.id,
        "sessionVersion": current_user.session_version,
    }
    url = await _begin(request, provider, flow)
    if url is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=api_error(ApiMessages.AUTH_OAUTH_FAILED),
        )
    return ConnectResponse(authorization_url=url)


@router.get("/{provider}/callback", include_in_schema=False)
@limiter.limit(SIGN_IN_RATE_LIMIT)
async def callback(
    request: Request,
    background_tasks: BackgroundTasks,
    provider: OAuthProvider = Depends(_enabled_provider),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """
    Finish a sign-in or a connection the provider redirected back from.

    Always answers with a redirect to the frontend. Only a sign-in gets a
    refresh cookie; a connection never does.
    """
    flow = request.session.get("flow")
    try:
        if request.query_params.get("error") == "access_denied":
            raise OAuthRejected(ApiMessages.AUTH_OAUTH_CANCELLED)
        if flow is None:
            raise OAuthRejected(ApiMessages.AUTH_OAUTH_FAILED)
        # Checks the state against this browser's session
        profile = await oauth_providers.fetch_profile(request, provider)

        if flow["connectUserId"] is None:
            user, raw_token, new_identity = await run_in_threadpool(
                _sign_in, db, profile, flow["language"], background_tasks
            )
            response = _to_frontend(flow["returnPath"])
            _set_refresh_cookie(response, raw_token)
        else:
            user = await run_in_threadpool(
                _connect, db, profile, flow, background_tasks
            )
            new_identity = True
            response = _to_frontend(
                f"{email_service.ACCOUNT_SETTINGS_PATH}&connected={provider.value}"
            )

        # After every commit, with no lock held; it never raises
        if new_identity:
            await avatar_service.import_avatar(db, user, profile.avatar_url)
        return response
    except OAuthRejected as rejected:
        return _failure(flow, rejected.code)
    except Exception as error:  # noqa: BLE001 - whatever the provider sent
        _log_failure("callback", provider, error)
        return _failure(flow, ApiMessages.AUTH_OAUTH_FAILED)
    finally:
        request.session.clear()
