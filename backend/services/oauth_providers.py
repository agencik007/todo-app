"""
Google and GitHub clients and what they report about the person signing in.

Authlib runs the authorization code flow (state, PKCE and, for Google, the ID
token and its nonce). This module turns the answer into a ProviderProfile and
decides whether the provider is authoritative for the email address. Tokens are
used for the profile calls only: never stored, never logged.
"""

import os
from dataclasses import dataclass
from functools import cache

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth, StarletteOAuth2App
from starlette.requests import Request

from config.oauth import OAuthProvider, provider_credentials, redirect_uri

_GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
_GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
_GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
_GITHUB_API_URL = "https://api.github.com"


@dataclass(frozen=True)
class ProviderProfile:
    """
    An identity as its provider reports it.

    The identity is (provider, subject), never the email. `authoritative` means
    the provider runs the mailbox, so it may open an existing account with that
    address.
    """

    provider: OAuthProvider
    subject: str
    email: str | None
    email_verified: bool
    authoritative: bool
    avatar_url: str | None


def _text(value: object) -> str | None:
    """The value if it is a non-empty string, else None."""
    return value if isinstance(value, str) and value else None


def google_profile(claims: dict) -> ProviderProfile:
    """
    Map the claims of a validated Google ID token.

    Raises:
        OAuthError: If there is no subject.
    """
    subject = _text(claims.get("sub"))
    if subject is None:
        raise OAuthError(description="Google sent no subject")

    email = _text(claims.get("email"))
    email_verified = email is not None and claims.get("email_verified") is True
    # Gmail addresses and Workspace domains (`hd`) are Google's own mailboxes.
    # For any other address Google only checked it once, maybe long ago.
    authoritative = email_verified and (
        email.lower().endswith("@gmail.com") or bool(claims.get("hd"))
    )
    return ProviderProfile(
        provider=OAuthProvider.GOOGLE,
        subject=subject,
        email=email,
        email_verified=email_verified,
        authoritative=authoritative,
        avatar_url=_text(claims.get("picture")),
    )


def github_profile(user: dict, emails: list[dict]) -> ProviderProfile:
    """
    Map the answers of GitHub's `/user` and `/user/emails`.

    Only the primary address counts, and only if verified. GitHub does not run
    anyone's mailbox, so it is never authoritative.

    Raises:
        OAuthError: If there is no numeric user id.
    """
    user_id = user.get("id")
    # type() and not isinstance(): True is an int too
    if type(user_id) is not int:
        raise OAuthError(description="GitHub sent no user id")

    email = next(
        (
            _text(entry.get("email"))
            for entry in emails
            if entry.get("primary") is True and entry.get("verified") is True
        ),
        None,
    )
    return ProviderProfile(
        provider=OAuthProvider.GITHUB,
        subject=str(user_id),
        email=email,
        email_verified=email is not None,
        authoritative=False,
        avatar_url=_text(user.get("avatar_url")),
    )


@cache
def get_client(provider: OAuthProvider) -> StarletteOAuth2App:
    """
    Authlib client of a provider, built once from the environment.

    Raises:
        RuntimeError: If the provider is not configured.
    """
    credentials = provider_credentials(provider)
    if credentials is None:
        raise RuntimeError(f"Social login is not configured for {provider.value}")
    client_id, client_secret = credentials

    # The endpoint variables let the e2e tests point at a fake provider
    if provider is OAuthProvider.GOOGLE:
        scope = "openid email profile"
        endpoints = {
            "server_metadata_url": os.getenv("GOOGLE_DISCOVERY_URL")
            or _GOOGLE_DISCOVERY_URL
        }
    else:
        scope = "read:user user:email"
        api_url = os.getenv("GITHUB_API_URL") or _GITHUB_API_URL
        endpoints = {
            "authorize_url": os.getenv("GITHUB_AUTHORIZE_URL") or _GITHUB_AUTHORIZE_URL,
            "access_token_url": os.getenv("GITHUB_TOKEN_URL") or _GITHUB_TOKEN_URL,
            # Paths are joined to it: without the slash its last part is lost
            "api_base_url": api_url.rstrip("/") + "/",
        }

    # A registry of its own: a shared one keeps the first registration for ever
    return OAuth().register(
        name=provider.value,
        client_id=client_id,
        client_secret=client_secret,
        client_kwargs={"scope": scope, "code_challenge_method": "S256"},
        **endpoints,
    )


def reset_clients() -> None:
    """Drop the cached clients, so the next one reads the environment again."""
    get_client.cache_clear()


async def start_authorization(request: Request, provider: OAuthProvider) -> str:
    """
    Begin a sign-in at the provider.

    Args:
        request: Request whose session receives the state.
        provider: A configured provider.

    Returns:
        str: Address to send the browser to.
    """
    client = get_client(provider)
    uri = redirect_uri(provider)
    data = await client.create_authorization_url(uri)
    await client.save_authorize_data(request, redirect_uri=uri, **data)
    return data["url"]


async def _github_get(
    client: StarletteOAuth2App, path: str, token: dict, params: dict | None = None
) -> object:
    response = await client.get(path, token=token, params=params)
    if response.status_code != 200:
        raise OAuthError(
            description=f"GitHub answered {response.status_code} for {path}"
        )
    return response.json()


async def fetch_profile(request: Request, provider: OAuthProvider) -> ProviderProfile:
    """
    Finish a sign-in from the provider's callback request.

    Args:
        request: The callback, with the session that started the sign-in.
        provider: A configured provider.

    Returns:
        ProviderProfile: Who the provider says signed in.

    Raises:
        OAuthError: If the state does not match this browser's session, the
            provider refused or an answer is unusable. Other failures (network,
            invalid ID token) raise their own exceptions.
    """
    client = get_client(provider)
    # Checks the state against the session before anything is sent, which binds
    # the sign-in to the browser that started it
    token = await client.authorize_access_token(request)

    if provider is OAuthProvider.GOOGLE:
        # Authlib fills `userinfo` after validating the ID token and its nonce.
        # Without an ID token, a `userinfo` field would be unvalidated.
        if "id_token" not in token or "userinfo" not in token:
            raise OAuthError(description="Google sent no ID token")
        claims = token["userinfo"]
        # Authlib checks the issuer, but of the audience only that a foreign
        # one names us in `azp`. This client has to be in it.
        audience = claims["aud"]
        if client.client_id not in (
            audience if isinstance(audience, list) else [audience]
        ):
            raise OAuthError(description="The ID token is for another client")
        return google_profile(claims)

    user = await _github_get(client, "user", token)
    # 100 is the largest page; the default of 30 could leave the primary out
    emails = await _github_get(client, "user/emails", token, {"per_page": 100})
    if not isinstance(user, dict) or not isinstance(emails, list):
        raise OAuthError(description="Unexpected answer from the GitHub API")
    return github_profile(user, emails)
