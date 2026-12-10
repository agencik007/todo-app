"""
Social login configuration: which providers are on and where they redirect to.

Everything is read from the environment at call time. A provider is on only
when its client id, client secret and OAUTH_REDIRECT_BASE_URL (the public URL
of this API) are all set, so the app can be deployed with the feature off.
"""

import enum
import os


class OAuthProvider(str, enum.Enum):
    """Identity providers a user can sign in with."""

    GOOGLE = "google"
    GITHUB = "github"


PROVIDER_NAMES: dict[OAuthProvider, str] = {
    OAuthProvider.GOOGLE: "Google",
    OAuthProvider.GITHUB: "GitHub",
}


def _redirect_base_url() -> str:
    return os.getenv("OAUTH_REDIRECT_BASE_URL", "").rstrip("/")


def provider_credentials(provider: OAuthProvider) -> tuple[str, str] | None:
    """Return (client id, client secret), or None if the provider is off."""
    client_id = os.getenv(f"{provider.name}_CLIENT_ID")
    client_secret = os.getenv(f"{provider.name}_CLIENT_SECRET")
    if not (client_id and client_secret and _redirect_base_url()):
        return None
    return client_id, client_secret


def enabled_providers() -> list[OAuthProvider]:
    """Providers that are fully configured, in the order they are offered."""
    return [p for p in OAuthProvider if provider_credentials(p) is not None]


def redirect_uri(provider: OAuthProvider) -> str:
    """
    Callback address registered at the provider.

    Built from configuration, not from the request: behind the reverse proxy
    the request host is not reliable.
    """
    return f"{_redirect_base_url()}/auth/{provider.value}/callback"
