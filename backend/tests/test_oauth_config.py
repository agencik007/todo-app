"""
Tests for the social login configuration and `GET /auth/providers`.

A provider is on only when its client id, client secret and the public base
URL of the API are all set.
"""

from config.oauth import OAuthProvider, redirect_uri


def test_no_providers_without_keys(client, monkeypatch):
    for var in ("GOOGLE_CLIENT_ID", "GITHUB_CLIENT_ID"):
        monkeypatch.delenv(var, raising=False)
    assert client.get("/auth/providers").json() == {"providers": []}


def test_provider_needs_id_secret_and_base_url(client, monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "id")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "secret")
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "")
    assert client.get("/auth/providers").json() == {"providers": []}
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000/")
    assert client.get("/auth/providers").json() == {"providers": ["github"]}
    assert (
        redirect_uri(OAuthProvider.GITHUB)
        == "http://localhost:8000/auth/github/callback"
    )


def test_provider_without_a_secret_is_off(client, monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "id")
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000")
    assert client.get("/auth/providers").json() == {"providers": []}


def test_providers_are_listed_google_first(client, monkeypatch):
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000")
    for name in ("GITHUB", "GOOGLE"):
        monkeypatch.setenv(f"{name}_CLIENT_ID", "id")
        monkeypatch.setenv(f"{name}_CLIENT_SECRET", "secret")
    assert client.get("/auth/providers").json() == {"providers": ["google", "github"]}
