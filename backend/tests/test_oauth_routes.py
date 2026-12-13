"""
Tests for the provider sign-in and connection routes (routes/oauth.py).

The callback is where an attacker arrives, so what each browser may complete,
what is refused and when a session starts are tested here. No test reaches
Google or GitHub: the two provider calls are faked, or answered by an
httpx2.MockTransport.
"""

import logging
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from authlib.integrations.base_client import OAuthError
from fastapi.testclient import TestClient

from config.oauth import OAuthProvider
from main import app
from models.oauth_account import OAuthAccount
from models.refresh_token import RefreshToken
from models.user import User
from routes import oauth as oauth_routes
from routes.auth import SECURE_COOKIES
from routes.oauth import safe_return_path
from services import auth_service, avatar_service, email_service, oauth_providers
from services.auth_service import hash_one_time_token, start_provider_session
from services.email_service import TRANSLATIONS
from services.oauth_providers import ProviderProfile
from tests.conftest import TestingSessionLocal

GITHUB = OAuthProvider.GITHUB
GOOGLE = OAuthProvider.GOOGLE
FRONTEND = "http://localhost:4200"
SETTINGS = f"{FRONTEND}/todos?settings=accounts"
AVATAR_URL = "https://avatars.githubusercontent.com/u/1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _profile(
    provider=GITHUB,
    subject="gh-1",
    email="new@example.com",
    authoritative=False,
    email_verified=True,
) -> ProviderProfile:
    return ProviderProfile(
        provider=provider,
        subject=subject,
        email=email,
        email_verified=email_verified,
        authoritative=authoritative,
        avatar_url=AVATAR_URL,
    )


class FakeProvider:
    """
    The two calls that leave the server.

    Like Authlib, the start leaves state in the session and the callback needs
    it, so a session cleared too early or too late shows up in the tests.
    """

    def __init__(self) -> None:
        self.profile = _profile()
        self.start_error: Exception | None = None
        self.fetch_error: Exception | None = None
        self.fetched = 0

    async def start_authorization(self, request, provider: OAuthProvider) -> str:
        if self.start_error is not None:
            raise self.start_error
        request.session[f"_state_{provider.value}"] = True
        return f"https://provider.test/{provider.value}/authorize"

    async def fetch_profile(self, request, provider: OAuthProvider) -> ProviderProfile:
        self.fetched += 1
        if request.session.pop(f"_state_{provider.value}", None) is None:
            raise OAuthError(description="state mismatch")
        if self.fetch_error is not None:
            raise self.fetch_error
        return self.profile


@pytest.fixture(autouse=True)
def frontend_url(monkeypatch) -> None:
    monkeypatch.setattr(email_service, "FRONTEND_URL", FRONTEND)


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


@pytest.fixture
def fake(monkeypatch) -> FakeProvider:
    provider = FakeProvider()
    monkeypatch.setattr(
        oauth_providers, "start_authorization", provider.start_authorization
    )
    monkeypatch.setattr(oauth_providers, "fetch_profile", provider.fetch_profile)
    return provider


@pytest.fixture(autouse=True)
def sent(monkeypatch) -> list[dict]:
    """Captures emails instead of sending them."""
    messages: list[dict] = []

    def fake_send(to_email, subject, html_content, text_content=None):
        messages.append(
            {
                "to": to_email,
                "subject": subject,
                "html": html_content,
                "text": text_content,
            }
        )
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send)
    return messages


@pytest.fixture(autouse=True)
def downloads(monkeypatch, tmp_path: Path) -> list[str]:
    """Records avatar downloads; each answers with a tiny image."""
    urls: list[str] = []

    async def download(url: str) -> bytes:
        urls.append(url)
        return PNG

    monkeypatch.setattr(avatar_service, "download_avatar", download)
    monkeypatch.setattr(avatar_service, "UPLOAD_DIR", tmp_path)
    return urls


def _start(client: TestClient, provider="github", **params):
    return client.get(f"/auth/{provider}/login", params=params, follow_redirects=False)


def _callback(client: TestClient, provider="github", **params):
    params = params or {"code": "c", "state": "s"}
    return client.get(
        f"/auth/{provider}/callback", params=params, follow_redirects=False
    )


def _connect(client: TestClient, provider="github"):
    return client.post(f"/auth/{provider}/connect")


def _sets_refresh_cookie(response) -> bool:
    return any(
        header.startswith("refresh_token=")
        for header in response.headers.get_list("set-cookie")
    )


def _assert_redirect(response, location: str) -> None:
    assert response.status_code == 303
    assert response.headers["location"] == location


def _assert_sign_in_refused(response, code: str) -> None:
    _assert_redirect(response, f"{FRONTEND}/login?error={code}")
    assert not _sets_refresh_cookie(response)


def _identities(db) -> list[tuple[int, OAuthProvider, str]]:
    db.expire_all()
    return sorted(
        (a.user_id, a.provider, a.subject) for a in db.query(OAuthAccount).all()
    )


def _account(db, email: str, identity: ProviderProfile | None = None, **fields) -> User:
    values = {
        "is_active": True,
        "is_verified": True,
        "email_proven_at": datetime.now(UTC),
    } | fields
    user = User(email=email, **values)
    if identity is not None:
        user.oauth_accounts = [
            OAuthAccount(
                provider=identity.provider,
                subject=identity.subject,
                email=identity.email,
            )
        ]
    db.add(user)
    db.commit()
    return user


# --- Starting ---


def test_login_redirects_to_the_provider(client, github_env, fake):
    _assert_redirect(_start(client), "https://provider.test/github/authorize")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/auth/google/login"),
        ("get", "/auth/google/callback"),
        ("post", "/auth/google/connect"),
    ],
)
def test_disabled_provider_is_not_found(
    authenticated_client, github_env, fake, method, path
):
    response = authenticated_client.request(method, path, follow_redirects=False)

    assert response.status_code == 404
    assert response.json()["detail"] == {
        "messageCode": "AUTH_OAUTH_PROVIDER_UNAVAILABLE"
    }


def test_login_that_cannot_start_returns_to_the_sign_in_page(client, github_env, fake):
    fake.start_error = httpx2.ConnectError("unreachable")

    _assert_sign_in_refused(_start(client), "AUTH_OAUTH_FAILED")

    # Nothing is left behind for a callback to use
    fake.start_error = None
    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")
    assert fake.fetched == 0


def test_connect_that_cannot_start_answers_502(authenticated_client, github_env, fake):
    fake.start_error = httpx2.ConnectError("unreachable")

    response = _connect(authenticated_client)

    assert response.status_code == 502
    assert response.json()["detail"] == {"messageCode": "AUTH_OAUTH_FAILED"}


def test_flow_routes_are_rate_limited_and_only_connect_is_in_the_schema():
    limits = {
        name: [str(limit.limit) for limit in values]
        for name, values in oauth_routes.limiter._route_limits.items()
    }

    assert limits["routes.oauth.login"] == ["10 per 1 minute"]
    assert limits["routes.oauth.callback"] == ["10 per 1 minute"]
    assert limits["routes.oauth.connect"] == ["10 per 1 minute"]
    paths = app.openapi()["paths"]
    assert "/auth/{provider}/connect" in paths
    assert "/auth/{provider}/login" not in paths
    assert "/auth/{provider}/callback" not in paths


def test_the_state_cookie_is_short_lived_and_limited_to_auth(client, github_env, fake):
    (cookie,) = _start(client).headers.get_list("set-cookie")
    parts = [part.strip().lower() for part in cookie.split(";")]

    assert parts[0].startswith("oauth_state=")
    for attribute in ("path=/auth", "max-age=600", "httponly", "samesite=lax"):
        assert attribute in parts
    assert ("secure" in parts) is SECURE_COOKIES


@pytest.mark.parametrize("secure", ["True", "False"])
def test_the_state_cookie_follows_secure_cookies(secure):
    # The middleware is configured at import, so each value needs a process
    code = (
        "from starlette.middleware.sessions import SessionMiddleware\n"
        "from main import app\n"
        "print(next(m for m in app.user_middleware if m.cls is SessionMiddleware)"
        ".kwargs['https_only'])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=os.environ | {"SECURE_COOKIES": secure},
        cwd=Path(__file__).parent.parent,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == secure


# --- Signing in ---


def test_sign_in_creates_the_account_and_starts_a_session(
    client, test_db, github_env, fake, sent, downloads
):
    _start(client, lang="pl")
    response = _callback(client)

    _assert_redirect(response, f"{FRONTEND}/todos")
    assert _sets_refresh_cookie(response)
    user = test_db.query(User).filter(User.email == "new@example.com").one()
    assert user.language == "pl"
    assert user.avatar_url is not None
    assert downloads == [AVATAR_URL]
    assert sent == []  # never for a new account

    refreshed = client.post("/auth/refresh")
    assert refreshed.status_code == 200
    me = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {refreshed.json()['accessToken']}"},
    )
    assert me.json()["email"] == "new@example.com"


@pytest.mark.parametrize("lang", [None, "de", "PL"])
def test_unknown_language_means_english(client, test_db, github_env, fake, lang):
    _start(client, **({} if lang is None else {"lang": lang}))
    _callback(client)

    assert test_db.query(User).one().language == "en"


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "todos",
        "//evil.com",
        "/\\evil.com",
        "\\\\evil.com",
        "https://evil.com",
        "javascript:alert(1)",
        "/\t/evil.com",
        "/todos\r\nSet-Cookie: a=b",
        "/todos\x00",
        "/todos\x7f",
    ],
)
def test_unsafe_return_path_is_replaced(value):
    assert safe_return_path(value) == "/todos"


@pytest.mark.parametrize("value", ["/", "/todos?action=new", "/categories#top"])
def test_relative_return_path_is_kept(value):
    assert safe_return_path(value) == value


@pytest.mark.parametrize(
    ("return_url", "path"),
    [
        ("//evil.com", "/todos"),
        ("/\\evil.com", "/todos"),
        ("https://evil.com", "/todos"),
        ("javascript:alert(1)", "/todos"),
        ("/todos?action=new", "/todos?action=new"),
    ],
)
def test_sign_in_returns_only_to_the_frontend(
    client, github_env, fake, return_url, path
):
    _start(client, returnUrl=return_url)

    _assert_redirect(_callback(client), f"{FRONTEND}{path}")


def test_callback_without_a_start_is_refused(client, test_db, github_env, fake):
    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")

    assert fake.fetched == 0
    assert test_db.query(User).count() == 0


def test_callback_cannot_be_replayed(client, test_db, github_env, fake):
    _start(client)
    assert _sets_refresh_cookie(_callback(client))

    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")

    assert fake.fetched == 1
    assert test_db.query(RefreshToken).count() == 1


@pytest.mark.parametrize(
    "error",
    [
        OAuthError(description="secret-token"),
        RuntimeError("secret-token"),
        ValueError("secret-token"),
        httpx2.ConnectError("secret-token"),
    ],
)
def test_failed_exchange_is_refused_and_logged_without_details(
    client, test_db, github_env, fake, caplog, error
):
    fake.fetch_error = error
    _start(client)

    with caplog.at_level(logging.DEBUG, logger="routes.oauth"):
        response = _callback(client)

    _assert_sign_in_refused(response, "AUTH_OAUTH_FAILED")
    assert test_db.query(User).count() == 0
    assert type(error).__name__ in caplog.text
    assert "secret-token" not in caplog.text
    # The flow is over: the same browser cannot try the callback again
    fake.fetch_error = None
    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")
    assert fake.fetched == 1


def test_cancelled_at_the_provider(client, github_env, fake):
    _start(client)

    response = _callback(client, error="access_denied", state="s")

    _assert_sign_in_refused(response, "AUTH_OAUTH_CANCELLED")
    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")
    assert fake.fetched == 0


def test_refused_sign_in_carries_the_reason(client, test_db, github_env, fake):
    _account(test_db, "new@example.com")
    _start(client)

    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_ACCOUNT_EXISTS")

    assert _identities(test_db) == []


def test_linking_by_email_notifies_the_account_address(
    client, test_db, google_env, fake, sent, downloads
):
    user = _account(test_db, "Jan@gmail.com", language="pl")
    fake.profile = _profile(GOOGLE, "g-1", "jan@gmail.com", authoritative=True)
    _start(client, "google")

    response = _callback(client, "google")

    assert _sets_refresh_cookie(response)
    assert _identities(test_db) == [(user.id, GOOGLE, "g-1")]
    (message,) = sent
    assert message["to"] == "Jan@gmail.com"
    assert message["subject"] == TRANSLATIONS["pl"]["provider_connected"]["subject"]
    assert "Google" in message["text"]
    assert SETTINGS in message["text"]
    assert downloads == [AVATAR_URL]


def test_linking_tells_which_providers_were_disconnected(
    client, unproven_user, google_env, fake, sent
):
    fake.profile = _profile(GOOGLE, "g-1", unproven_user.email, authoritative=True)
    _start(client, "google")

    _callback(client, "google")

    (message,) = sent
    removed = TRANSLATIONS["en"]["provider_connected"]["removed_text"]
    assert removed.format(removed="GitHub") in message["text"]


def test_signing_in_again_changes_nothing_and_sends_nothing(
    client, test_db, github_env, fake, sent, downloads
):
    _account(test_db, "new@example.com", identity=fake.profile)
    _start(client)

    assert _sets_refresh_cookie(_callback(client))

    assert sent == []
    assert downloads == []


def _unlink(db, user_id: int) -> None:
    db.query(OAuthAccount).filter(OAuthAccount.user_id == user_id).delete()


def _deactivate(db, user_id: int) -> None:
    db.get(User, user_id).is_active = False


@pytest.mark.parametrize("change", [_unlink, _deactivate])
def test_no_session_if_the_account_changes_after_the_rules(
    client, test_db, github_env, fake, monkeypatch, change
):
    user = _account(test_db, "new@example.com", identity=fake.profile)
    user_id = user.id
    real_lock_user = auth_service.lock_user

    # The rules lock through their own import, so this runs between them and
    # the start of the session
    def lock_user(db, locked_id):
        with TestingSessionLocal() as other:
            change(other, user_id)
            other.commit()
        return real_lock_user(db, locked_id)

    monkeypatch.setattr(auth_service, "lock_user", lock_user)
    _start(client)

    _assert_sign_in_refused(_callback(client), "AUTH_OAUTH_FAILED")

    assert test_db.query(RefreshToken).count() == 0


# --- Starting a session ---


def test_start_provider_session(test_db):
    user = _account(test_db, "new@example.com", identity=_profile())

    raw_token = start_provider_session(test_db, user.id, GITHUB, "gh-1")

    assert not test_db.in_transaction()
    record = test_db.query(RefreshToken).one()
    assert record.user_id == user.id
    assert record.token_hash == hash_one_time_token(raw_token)


@pytest.mark.parametrize(("provider", "subject"), [(GOOGLE, "gh-1"), (GITHUB, "other")])
def test_start_provider_session_needs_that_identity(test_db, provider, subject):
    user = _account(test_db, "new@example.com", identity=_profile())

    assert start_provider_session(test_db, user.id, provider, subject) is None

    assert not test_db.in_transaction()
    assert test_db.query(RefreshToken).count() == 0


def test_start_provider_session_refuses_another_users_identity(test_db, test_user):
    _account(test_db, "new@example.com", identity=_profile())

    assert start_provider_session(test_db, test_user.id, GITHUB, "gh-1") is None
    assert test_db.query(RefreshToken).count() == 0


def test_start_provider_session_refuses_an_inactive_or_missing_user(test_db):
    user = _account(test_db, "new@example.com", identity=_profile(), is_active=False)
    user_id = user.id

    assert start_provider_session(test_db, user_id, GITHUB, "gh-1") is None
    assert start_provider_session(test_db, user_id + 1, GITHUB, "gh-1") is None
    assert not test_db.in_transaction()
    assert test_db.query(RefreshToken).count() == 0


# --- Connecting ---


def test_connect_needs_a_signed_in_user(client, github_env, fake):
    assert _connect(client).status_code == 401


def test_connect_adds_the_identity_and_sends_one_email(
    authenticated_client, test_db, test_user, github_env, fake, sent, downloads
):
    fake.profile = _profile(email="other@example.com")

    started = _connect(authenticated_client)
    assert started.json() == {
        "authorizationUrl": "https://provider.test/github/authorize"
    }
    response = _callback(authenticated_client)

    _assert_redirect(response, f"{SETTINGS}&connected=github")
    assert not _sets_refresh_cookie(response)
    assert _identities(test_db) == [(test_user.id, GITHUB, "gh-1")]
    assert test_db.query(RefreshToken).count() == 0
    (message,) = sent
    assert message["to"] == test_user.email  # never the provider's address
    assert "GitHub" in message["text"]
    assert downloads == [AVATAR_URL]


def test_another_browser_cannot_complete_a_connection(
    authenticated_client, test_db, github_env, fake, sent
):
    _connect(authenticated_client)

    with TestClient(app) as other_browser:
        response = _callback(other_browser)

    _assert_sign_in_refused(response, "AUTH_OAUTH_FAILED")
    assert fake.fetched == 0
    assert _identities(test_db) == []
    assert sent == []


def test_logout_ends_a_pending_connection(
    authenticated_client, test_db, github_env, fake
):
    _connect(authenticated_client)
    assert authenticated_client.post("/auth/logout").status_code == 200

    response = _callback(authenticated_client)

    _assert_sign_in_refused(response, "AUTH_OAUTH_FAILED")
    assert _identities(test_db) == []


def test_ended_sessions_cancel_a_pending_connection(
    authenticated_client, test_db, test_user, github_env, fake, sent
):
    _connect(authenticated_client)
    # What a password reset or the first proof does
    with TestingSessionLocal() as other:
        auth_service.end_issued_access_tokens(other.get(User, test_user.id))
        other.commit()

    response = _callback(authenticated_client)

    _assert_redirect(response, f"{SETTINGS}&error=AUTH_OAUTH_FAILED")
    assert _identities(test_db) == []
    assert sent == []


def test_deleted_user_cannot_complete_a_connection(
    authenticated_client, test_db, test_user, github_env, fake
):
    _connect(authenticated_client)
    with TestingSessionLocal() as other:
        other.delete(other.get(User, test_user.id))
        other.commit()

    response = _callback(authenticated_client)

    _assert_redirect(response, f"{SETTINGS}&error=AUTH_OAUTH_FAILED")
    assert _identities(test_db) == []


def test_inactive_user_cannot_complete_a_connection(
    authenticated_client, test_db, test_user, github_env, fake
):
    _connect(authenticated_client)
    with TestingSessionLocal() as other:
        _deactivate(other, test_user.id)
        other.commit()

    response = _callback(authenticated_client)

    _assert_redirect(response, f"{SETTINGS}&error=AUTH_INACTIVE_USER")
    assert _identities(test_db) == []


def test_connecting_an_identity_of_someone_else_is_refused(
    authenticated_client, test_db, github_env, fake, sent
):
    owner = _account(test_db, "owner@example.com", identity=fake.profile)
    _connect(authenticated_client)

    response = _callback(authenticated_client)

    _assert_redirect(response, f"{SETTINGS}&error=USER_IDENTITY_TAKEN")
    assert not _sets_refresh_cookie(response)
    assert _identities(test_db) == [(owner.id, GITHUB, "gh-1")]
    assert sent == []


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"error": "access_denied", "state": "s"}, "AUTH_OAUTH_CANCELLED"),
        ({"code": "c", "state": "s"}, "AUTH_OAUTH_FAILED"),
    ],
)
def test_failed_connection_returns_to_settings(
    authenticated_client, github_env, fake, params, code
):
    fake.fetch_error = RuntimeError("boom")
    _connect(authenticated_client)

    response = _callback(authenticated_client, **params)

    _assert_redirect(response, f"{SETTINGS}&error={code}")


def test_signing_in_replaces_a_pending_connection(
    authenticated_client, test_db, test_user, github_env, fake
):
    _connect(authenticated_client)
    _start(authenticated_client)

    _callback(authenticated_client)

    new_user = test_db.query(User).filter(User.email == "new@example.com").one()
    assert _identities(test_db) == [(new_user.id, GITHUB, "gh-1")]


# --- With Authlib itself ---


def _answer_github(request: httpx2.Request) -> httpx2.Response:
    if request.url.path.endswith("access_token"):
        return httpx2.Response(
            200, json={"access_token": "a-token", "token_type": "bearer"}
        )
    if request.url.path.endswith("emails"):
        return httpx2.Response(
            200,
            json=[{"email": "new@example.com", "primary": True, "verified": True}],
        )
    return httpx2.Response(200, json={"id": 7})


def test_only_the_browser_that_started_can_finish(client, test_db, github_env):
    github = oauth_providers.get_client(GITHUB)
    github.client_kwargs["transport"] = httpx2.MockTransport(_answer_github)

    location = _start(client).headers["location"]
    state = parse_qs(urlsplit(location).query)["state"][0]

    with TestClient(app) as other_browser:
        # With no flow of its own, and with one: the state does not match
        _assert_sign_in_refused(
            _callback(other_browser, code="c", state=state), "AUTH_OAUTH_FAILED"
        )
        _start(other_browser)
        _assert_sign_in_refused(
            _callback(other_browser, code="c", state=state), "AUTH_OAUTH_FAILED"
        )
    assert test_db.query(User).count() == 0

    response = _callback(client, code="c", state=state)

    _assert_redirect(response, f"{FRONTEND}/todos")
    assert _sets_refresh_cookie(response)
    assert _identities(test_db)[0][1:] == (GITHUB, "7")
