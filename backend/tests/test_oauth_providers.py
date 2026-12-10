"""
Tests for the Google and GitHub clients (services/oauth_providers.py).

What a provider reports decides whose account is opened, so the mapping of its
claims and the checks on the way to them are tested here. Every request goes to
an httpx2.MockTransport: nothing here reaches Google or GitHub.
"""

import time
from collections.abc import Callable
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx2
import pytest
from authlib.integrations.base_client import OAuthError
from joserfc import jwt
from joserfc.errors import InvalidClaimError, MissingClaimError
from joserfc.jwk import RSAKey
from starlette.requests import Request

from config.oauth import OAuthProvider, redirect_uri
from services import oauth_providers
from services.oauth_providers import ProviderProfile, github_profile, google_profile

Handler = Callable[[httpx2.Request], httpx2.Response]

ACCESS_TOKEN = "test-access-token"
GOOGLE_FAKE = "https://google.test"
GITHUB_USER = {"id": 12345, "avatar_url": "https://avatars.githubusercontent.com/u/1"}
GITHUB_EMAILS = [
    {"email": "second@example.com", "primary": False, "verified": True},
    {"email": "jan@gmail.com", "primary": True, "verified": True},
]


@pytest.fixture
def github_env(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_CLIENT_ID", "github-id")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "github-secret")
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000")


@pytest.fixture
def google_env(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "google-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv(
        "GOOGLE_DISCOVERY_URL", f"{GOOGLE_FAKE}/.well-known/openid-configuration"
    )


def serve(provider: OAuthProvider, handler: Handler) -> list[httpx2.Request]:
    """Answer the client's requests with `handler`; returns the log of them."""
    requests: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return handler(request)

    client = oauth_providers.get_client(provider)
    client.client_kwargs["transport"] = httpx2.MockTransport(record)
    return requests


def make_request(session: dict, **query: str) -> Request:
    """The parts of a callback request that Authlib reads."""
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/auth/callback",
            "query_string": urlencode(query).encode(),
            "headers": [],
            "session": session,
        }
    )


def query_of(url: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


async def start(provider: OAuthProvider) -> tuple[dict, dict[str, str]]:
    """Start a sign-in; returns the session and the authorization parameters."""
    session: dict = {}
    url = await oauth_providers.start_authorization(make_request(session), provider)
    return session, query_of(url)


# Claim mapping


@pytest.mark.parametrize(
    ("email", "verified", "hd", "email_verified", "authoritative"),
    [
        ("jan@gmail.com", True, None, True, True),
        ("Jan@GMail.com", True, None, True, True),
        ("jan@firma.com", True, "firma.com", True, True),
        ("jan@firma.com", True, None, True, False),
        ("jan@firma.com", True, "", True, False),
        ("jan@gmail.com", False, None, False, False),
        ("jan@gmail.com", "true", None, False, False),
        ("jan@gmail.com", 1, None, False, False),
        ("jan@firma.com", False, "firma.com", False, False),
        ("jan@gmail.com.evil.com", True, None, True, False),
        ("jan@evilgmail.com", True, None, True, False),
    ],
)
def test_google_authority(
    email: str,
    verified: object,
    hd: str | None,
    email_verified: bool,
    authoritative: bool,
):
    claims = {"sub": "g-1", "email": email, "email_verified": verified}
    if hd is not None:
        claims["hd"] = hd

    profile = google_profile(claims)

    assert profile.email == email
    assert profile.email_verified is email_verified
    assert profile.authoritative is authoritative


def test_google_profile_takes_subject_and_picture():
    profile = google_profile(
        {
            "sub": "g-1",
            "email": "jan@gmail.com",
            "email_verified": True,
            "picture": "https://lh3.googleusercontent.com/a/x",
        }
    )

    assert profile == ProviderProfile(
        provider=OAuthProvider.GOOGLE,
        subject="g-1",
        email="jan@gmail.com",
        email_verified=True,
        authoritative=True,
        avatar_url="https://lh3.googleusercontent.com/a/x",
    )


def test_google_profile_without_email_is_not_verified():
    profile = google_profile({"sub": "g-1", "email_verified": True, "hd": "firma.com"})

    assert profile.email is None
    assert profile.email_verified is False
    assert profile.authoritative is False
    assert profile.avatar_url is None


@pytest.mark.parametrize("claims", [{}, {"sub": None}, {"sub": ""}])
def test_google_profile_needs_a_subject(claims: dict):
    with pytest.raises(OAuthError):
        google_profile({"email": "jan@gmail.com", "email_verified": True, **claims})


def test_github_is_never_authoritative():
    profile = github_profile(GITHUB_USER, GITHUB_EMAILS)

    assert profile == ProviderProfile(
        provider=OAuthProvider.GITHUB,
        subject="12345",
        email="jan@gmail.com",
        email_verified=True,
        authoritative=False,
        avatar_url="https://avatars.githubusercontent.com/u/1",
    )


@pytest.mark.parametrize(
    "emails",
    [
        [],
        [
            {"email": "jan@gmail.com", "primary": True, "verified": False},
            {"email": "second@example.com", "primary": False, "verified": True},
        ],
        [{"email": "jan@gmail.com", "primary": True, "verified": "true"}],
        [{"email": "", "primary": True, "verified": True}],
    ],
)
def test_github_email_must_be_primary_and_verified(emails: list[dict]):
    profile = github_profile({"id": 1}, emails)

    assert profile.email is None
    assert profile.email_verified is False
    assert profile.authoritative is False


@pytest.mark.parametrize(
    "user", [{}, {"id": None}, {"id": ""}, {"id": "None"}, {"id": True}]
)
def test_github_profile_needs_a_numeric_id(user: dict):
    with pytest.raises(OAuthError):
        github_profile(user, GITHUB_EMAILS)


# Clients


def test_disabled_provider_has_no_client():
    with pytest.raises(RuntimeError):
        oauth_providers.get_client(OAuthProvider.GITHUB)


def test_clients_are_cached_until_reset(github_env, monkeypatch):
    first = oauth_providers.get_client(OAuthProvider.GITHUB)
    monkeypatch.setenv("GITHUB_CLIENT_ID", "other-id")

    assert oauth_providers.get_client(OAuthProvider.GITHUB) is first
    oauth_providers.reset_clients()
    assert oauth_providers.get_client(OAuthProvider.GITHUB).client_id == "other-id"


def test_empty_endpoint_variables_mean_the_real_providers(
    github_env, google_env, monkeypatch
):
    for var in (
        "GOOGLE_DISCOVERY_URL",
        "GITHUB_AUTHORIZE_URL",
        "GITHUB_TOKEN_URL",
        "GITHUB_API_URL",
    ):
        monkeypatch.setenv(var, "")

    github = oauth_providers.get_client(OAuthProvider.GITHUB)
    google = oauth_providers.get_client(OAuthProvider.GOOGLE)

    assert github.authorize_url == "https://github.com/login/oauth/authorize"
    assert github.access_token_url == "https://github.com/login/oauth/access_token"
    assert github.api_base_url == "https://api.github.com/"
    assert (
        google._server_metadata_url
        == "https://accounts.google.com/.well-known/openid-configuration"
    )


@pytest.mark.asyncio
async def test_start_authorization_saves_the_state_in_the_session(github_env):
    session, query = await start(OAuthProvider.GITHUB)

    assert query["client_id"] == "github-id"
    assert query["redirect_uri"] == redirect_uri(OAuthProvider.GITHUB)
    assert query["scope"] == "read:user user:email"
    assert query["code_challenge"]
    assert query["code_challenge_method"] == "S256"
    assert list(session) == [f"_state_github_{query['state']}"]


@pytest.mark.asyncio
async def test_google_authorization_asks_for_identity_with_pkce_and_nonce(google_env):
    serve(OAuthProvider.GOOGLE, FakeGoogle())

    session, query = await start(OAuthProvider.GOOGLE)

    assert query["scope"] == "openid email profile"
    assert query["code_challenge_method"] == "S256"
    assert query["nonce"]
    assert list(session) == [f"_state_google_{query['state']}"]


# State check


@pytest.mark.asyncio
async def test_callback_without_saved_state_sends_nothing(github_env):
    requests = serve(OAuthProvider.GITHUB, fake_github())

    with pytest.raises(OAuthError):
        await oauth_providers.fetch_profile(
            make_request({}, code="code", state="forged"), OAuthProvider.GITHUB
        )

    assert requests == []


@pytest.mark.asyncio
async def test_callback_with_another_state_sends_nothing(github_env):
    requests = serve(OAuthProvider.GITHUB, fake_github())
    session, _ = await start(OAuthProvider.GITHUB)

    with pytest.raises(OAuthError):
        await oauth_providers.fetch_profile(
            make_request(session, code="code", state="forged"), OAuthProvider.GITHUB
        )

    assert requests == []


# GitHub calls


def fake_github(
    *,
    token: httpx2.Response | None = None,
    user: httpx2.Response | None = None,
    emails: httpx2.Response | None = None,
) -> Handler:
    """GitHub's token endpoint and API, with any answer replaceable."""
    answers = {
        "/login/oauth/access_token": token
        or httpx2.Response(
            200, json={"access_token": ACCESS_TOKEN, "token_type": "bearer"}
        ),
        "/user": user or httpx2.Response(200, json=GITHUB_USER),
        "/user/emails": emails or httpx2.Response(200, json=GITHUB_EMAILS),
    }
    return lambda request: answers[request.url.path]


async def sign_in_with_github(handler: Handler) -> ProviderProfile:
    serve(OAuthProvider.GITHUB, handler)
    session, query = await start(OAuthProvider.GITHUB)
    return await oauth_providers.fetch_profile(
        make_request(session, code="code", state=query["state"]), OAuthProvider.GITHUB
    )


@pytest.mark.asyncio
async def test_github_profile_is_fetched_with_the_token(github_env):
    requests = serve(OAuthProvider.GITHUB, fake_github())
    session, query = await start(OAuthProvider.GITHUB)

    profile = await oauth_providers.fetch_profile(
        make_request(session, code="code", state=query["state"]), OAuthProvider.GITHUB
    )

    assert profile.subject == "12345"
    assert profile.email == "jan@gmail.com"
    assert [str(request.url) for request in requests] == [
        "https://github.com/login/oauth/access_token",
        "https://api.github.com/user",
        # The primary address must not be left on a second page
        "https://api.github.com/user/emails?per_page=100",
    ]
    assert "code_verifier" in parse_qs(requests[0].content.decode())
    assert all(
        request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        for request in requests[1:]
    )
    # The state is single use and nothing from the exchange is kept
    assert session == {}


@pytest.mark.asyncio
async def test_github_api_url_may_have_a_path(github_env, monkeypatch):
    monkeypatch.setenv("GITHUB_API_URL", "http://fake.test/github/api")

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/github/api/user":
            return httpx2.Response(200, json=GITHUB_USER)
        if request.url.path == "/github/api/user/emails":
            return httpx2.Response(200, json=GITHUB_EMAILS)
        return fake_github()(request)

    profile = await sign_in_with_github(handler)

    assert profile.subject == "12345"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answers",
    [
        {"user": httpx2.Response(500, json=GITHUB_USER)},
        {"user": httpx2.Response(401, json={"message": "Bad credentials"})},
        {"user": httpx2.Response(201, json=GITHUB_USER)},
        {"user": httpx2.Response(200, json={})},
        {"user": httpx2.Response(200, json=[GITHUB_USER])},
        {"emails": httpx2.Response(403, json=GITHUB_EMAILS)},
        {"emails": httpx2.Response(200, json={})},
        {"token": httpx2.Response(200, json={"error": "bad_verification_code"})},
    ],
)
async def test_failed_github_answer_gives_no_profile(github_env, answers: dict):
    with pytest.raises(OAuthError):
        await sign_in_with_github(fake_github(**answers))


# Google ID token


class FakeGoogle:
    """Google's discovery document, keys and token endpoint."""

    key = RSAKey.generate_key(2048, parameters={"kid": "test-key"})

    def __init__(self) -> None:
        self.token_response: dict = {}

    def id_token(self, **overrides: object) -> str:
        now = int(time.time())
        claims = {
            "iss": GOOGLE_FAKE,
            "aud": "google-id",
            "sub": "g-1",
            "email": "jan@gmail.com",
            "email_verified": True,
            "iat": now,
            "exp": now + 300,
            **overrides,
        }
        return jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, self.key)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        answers = {
            "/.well-known/openid-configuration": {
                "issuer": GOOGLE_FAKE,
                "authorization_endpoint": f"{GOOGLE_FAKE}/authorize",
                "token_endpoint": f"{GOOGLE_FAKE}/token",
                "jwks_uri": f"{GOOGLE_FAKE}/jwks",
            },
            "/jwks": {"keys": [self.key.as_dict(private=False)]},
            "/token": self.token_response,
        }
        return httpx2.Response(200, json=answers[request.url.path])


async def sign_in_with_google(
    build_response: Callable[[FakeGoogle, str], dict],
) -> ProviderProfile:
    """Run a whole sign-in; `build_response` gets the nonce that was sent."""
    google = FakeGoogle()
    serve(OAuthProvider.GOOGLE, google)
    session, query = await start(OAuthProvider.GOOGLE)
    google.token_response = {
        "access_token": ACCESS_TOKEN,
        "token_type": "Bearer",
        **build_response(google, query["nonce"]),
    }
    return await oauth_providers.fetch_profile(
        make_request(session, code="code", state=query["state"]), OAuthProvider.GOOGLE
    )


@pytest.mark.asyncio
async def test_google_profile_comes_from_the_id_token(google_env):
    profile = await sign_in_with_google(
        lambda google, nonce: {"id_token": google.id_token(nonce=nonce)}
    )

    assert profile.subject == "g-1"
    assert profile.email == "jan@gmail.com"
    assert profile.authoritative is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"nonce": "another"}, InvalidClaimError),
        ({"iss": "https://evil.test"}, InvalidClaimError),
        ({"aud": "another-client"}, MissingClaimError),
    ],
)
async def test_google_id_token_is_validated(
    google_env, overrides: dict, error: type[Exception]
):
    with pytest.raises(error):
        await sign_in_with_google(
            lambda google, nonce: {
                "id_token": google.id_token(**{"nonce": nonce, **overrides})
            }
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "audience", ["another-client", ["another-client", "a-third-client"]]
)
async def test_google_id_token_for_another_client_is_refused(
    google_env, audience: str | list[str]
):
    # Naming this client as authorized party is not enough to be an audience
    with pytest.raises(OAuthError):
        await sign_in_with_google(
            lambda google, nonce: {
                "id_token": google.id_token(nonce=nonce, aud=audience, azp="google-id")
            }
        )


@pytest.mark.asyncio
async def test_google_audience_may_be_a_list_with_this_client(google_env):
    profile = await sign_in_with_google(
        lambda google, nonce: {
            "id_token": google.id_token(
                nonce=nonce, aud=["google-id", "another-client"], azp="google-id"
            )
        }
    )

    assert profile.subject == "g-1"


@pytest.mark.asyncio
async def test_google_claims_without_an_id_token_are_ignored(google_env):
    unsigned = {"sub": "g-1", "email": "jan@gmail.com", "email_verified": True}

    with pytest.raises(OAuthError):
        await sign_in_with_google(lambda google, nonce: {"userinfo": unsigned})
