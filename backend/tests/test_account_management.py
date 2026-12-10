"""
Tests for managing sign-in methods: the list of connections, disconnecting a
provider, setting a password by email, and deleting an account by email link.
"""

import re
from datetime import UTC, datetime, timedelta

import pytest
from starlette.requests import Request

from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.refresh_token import RefreshToken
from models.todo import Todo
from models.user import User
from routes import auth as auth_routes
from routes import users as users_routes
from services import auth_service, avatar_service, email_service, oauth_identity
from services.auth_service import hash_one_time_token, issue_refresh_token

DELETION_PATH = "/auth/confirm-account-deletion"


def _bearer(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_service.create_user_access_token(user)}"}


def _identity(provider: OAuthProvider, email: str = "who@example.com") -> OAuthAccount:
    return OAuthAccount(provider=provider, subject=f"{provider.value}-1", email=email)


def _enable(monkeypatch, *providers: OAuthProvider) -> None:
    """Switch the given providers on (and every other one off)."""
    monkeypatch.setenv("OAUTH_REDIRECT_BASE_URL", "http://localhost:8000")
    for provider in providers:
        monkeypatch.setenv(f"{provider.name}_CLIENT_ID", f"{provider.value}-id")
        monkeypatch.setenv(f"{provider.name}_CLIENT_SECRET", f"{provider.value}-secret")


@pytest.fixture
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
    monkeypatch.setattr(email_service, "FRONTEND_URL", "http://localhost:4200")
    return messages


@pytest.fixture
def uploads_removed(monkeypatch) -> list[int]:
    """Records whose uploads were removed instead of touching the disk."""
    removed: list[int] = []
    monkeypatch.setattr(avatar_service, "remove_user_uploads", removed.append)
    return removed


def _link_token(message: dict, path: str) -> str:
    match = re.search(rf"http://localhost:4200/{path}/([\w-]+)", message["text"])
    assert match, message["text"]
    return match.group(1)


def _store_deletion_token(
    test_db, user: User, raw: str = "deletion-token", *, expires_in=timedelta(hours=1)
) -> str:
    user.account_deletion_token = hash_one_time_token(raw)
    user.account_deletion_expires_at = datetime.now(UTC) + expires_in
    test_db.commit()
    return raw


# =============================================================================
# GET /users/me/connections
# =============================================================================


class TestConnections:
    def test_lists_connections_ordered_by_provider(self, client, test_db, test_user):
        test_user.oauth_accounts.extend(
            [
                _identity(OAuthProvider.GOOGLE, "g@example.com"),
                _identity(OAuthProvider.GITHUB, "h@example.com"),
            ]
        )
        test_db.commit()

        response = client.get("/users/me/connections", headers=_bearer(test_user))

        assert response.status_code == 200
        body = response.json()
        assert body["hasPassword"] is True
        assert body["emailProven"] is True
        assert [c["provider"] for c in body["connections"]] == ["github", "google"]
        assert body["connections"][0]["email"] == "h@example.com"
        assert body["connections"][0]["createdAt"]
        assert set(body["connections"][0]) == {"provider", "email", "createdAt"}

    def test_account_without_connections(self, client, test_user):
        response = client.get("/users/me/connections", headers=_bearer(test_user))

        assert response.json() == {
            "hasPassword": True,
            "emailProven": True,
            "connections": [],
        }

    def test_unproven_account_without_password(self, client, unproven_user):
        response = client.get("/users/me/connections", headers=_bearer(unproven_user))

        body = response.json()
        assert body["hasPassword"] is False
        assert body["emailProven"] is False
        assert [c["provider"] for c in body["connections"]] == ["github"]

    def test_disabled_provider_is_still_listed(
        self, client, unproven_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE)  # GitHub (connected) is off

        response = client.get("/users/me/connections", headers=_bearer(unproven_user))

        assert [c["provider"] for c in response.json()["connections"]] == ["github"]

    def test_requires_sign_in(self, client):
        assert client.get("/users/me/connections").status_code == 401

    def test_does_not_list_other_users_connections(
        self, client, test_user, unproven_user
    ):
        response = client.get("/users/me/connections", headers=_bearer(test_user))

        assert response.json()["connections"] == []

    def test_refused_for_unverified_user(self, client, test_db, test_user):
        test_user.is_verified = False
        test_db.commit()

        response = client.get("/users/me/connections", headers=_bearer(test_user))

        assert response.status_code == 403

    def test_refused_for_inactive_user(self, client, test_db, test_user):
        test_user.is_active = False
        test_db.commit()

        response = client.get("/users/me/connections", headers=_bearer(test_user))

        assert response.status_code == 403


# =============================================================================
# DELETE /users/me/connections/{provider}
# =============================================================================


def _passwordless_with(test_db, passwordless_user, *providers: OAuthProvider) -> User:
    for provider in providers:
        passwordless_user.oauth_accounts.append(_identity(provider))
    test_db.commit()
    return passwordless_user


def _providers_of(test_db, user: User) -> list[str]:
    test_db.expire_all()
    return sorted(
        a.provider.value
        for a in test_db.query(OAuthAccount).filter(OAuthAccount.user_id == user.id)
    )


class TestDisconnect:
    def test_refuses_the_only_sign_in_method(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)
        user = _passwordless_with(test_db, passwordless_user, OAuthProvider.GITHUB)

        response = client.delete("/users/me/connections/github", headers=_bearer(user))

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_LAST_SIGN_IN_METHOD"
        assert _providers_of(test_db, user) == ["github"]

    def test_allowed_once_a_password_exists(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)
        user = _passwordless_with(test_db, passwordless_user, OAuthProvider.GITHUB)
        user.hashed_password = auth_service.hash_password("testpassword123")
        test_db.commit()

        response = client.delete("/users/me/connections/github", headers=_bearer(user))

        assert response.status_code == 200
        assert response.json()["message"] == "USER_PROVIDER_DISCONNECTED"
        assert _providers_of(test_db, user) == []

    def test_allowed_with_another_enabled_provider(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)
        user = _passwordless_with(
            test_db, passwordless_user, OAuthProvider.GITHUB, OAuthProvider.GOOGLE
        )

        response = client.delete("/users/me/connections/github", headers=_bearer(user))

        assert response.status_code == 200
        assert _providers_of(test_db, user) == ["google"]

    def test_a_disabled_second_provider_does_not_count(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE)  # GitHub has no keys
        user = _passwordless_with(
            test_db, passwordless_user, OAuthProvider.GITHUB, OAuthProvider.GOOGLE
        )

        response = client.delete("/users/me/connections/google", headers=_bearer(user))

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_LAST_SIGN_IN_METHOD"
        assert _providers_of(test_db, user) == ["github", "google"]

    def test_a_disabled_provider_can_still_be_removed(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE)  # GitHub has no keys
        user = _passwordless_with(
            test_db, passwordless_user, OAuthProvider.GITHUB, OAuthProvider.GOOGLE
        )

        response = client.delete("/users/me/connections/github", headers=_bearer(user))

        assert response.status_code == 200
        assert _providers_of(test_db, user) == ["google"]

    def test_not_connected_is_404(self, client, test_user, monkeypatch):
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)

        response = client.delete(
            "/users/me/connections/google", headers=_bearer(test_user)
        )

        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "USER_PROVIDER_NOT_CONNECTED"

    def test_leaves_other_users_identities_alone(
        self, client, test_db, test_user, unproven_user
    ):
        response = client.delete(
            "/users/me/connections/github", headers=_bearer(test_user)
        )

        assert response.status_code == 404
        assert _providers_of(test_db, unproven_user) == ["github"]

    def test_unknown_provider_is_refused(self, client, test_user):
        response = client.delete(
            "/users/me/connections/facebook", headers=_bearer(test_user)
        )

        assert response.status_code == 422

    def test_requires_sign_in(self, client):
        assert client.delete("/users/me/connections/github").status_code == 401

    def test_refused_for_unverified_user(self, client, test_db, test_user):
        test_user.is_verified = False
        test_db.commit()

        response = client.delete(
            "/users/me/connections/github", headers=_bearer(test_user)
        )

        assert response.status_code == 403

    def test_rule_is_checked_under_the_user_lock(
        self, client, test_db, passwordless_user, monkeypatch
    ):
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)
        user = _passwordless_with(test_db, passwordless_user, OAuthProvider.GITHUB)
        locked: list[int] = []
        real_lock_user = oauth_identity.lock_user

        def lock_user(db, user_id):
            locked.append(user_id)
            return real_lock_user(db, user_id)

        monkeypatch.setattr(oauth_identity, "lock_user", lock_user)

        client.delete("/users/me/connections/github", headers=_bearer(user))

        assert locked == [user.id]

    def test_a_password_removed_meanwhile_is_seen(
        self, test_db, passwordless_user, monkeypatch
    ):
        """The password the route saw may be gone by the time the lock is taken."""
        _enable(monkeypatch, OAuthProvider.GOOGLE, OAuthProvider.GITHUB)
        user = _passwordless_with(test_db, passwordless_user, OAuthProvider.GITHUB)
        user.hashed_password = auth_service.hash_password("testpassword123")
        test_db.commit()
        real_lock_user = oauth_identity.lock_user

        def lock_user(db, user_id):
            # First proof of the mailbox elsewhere drops the password
            from tests.conftest import TestingSessionLocal

            with TestingSessionLocal() as other:
                other.query(User).filter(User.id == user_id).update(
                    {User.hashed_password: None}
                )
                other.commit()
            return real_lock_user(db, user_id)

        monkeypatch.setattr(oauth_identity, "lock_user", lock_user)

        with pytest.raises(oauth_identity.OAuthRejected) as rejected:
            oauth_identity.disconnect_provider(test_db, user, OAuthProvider.GITHUB)

        assert rejected.value.code.value == "USER_LAST_SIGN_IN_METHOD"
        assert _providers_of(test_db, user) == ["github"]


# =============================================================================
# POST /users/me/password-setup
# =============================================================================


class TestPasswordSetup:
    def test_sends_a_link_that_sets_the_password(
        self, client, test_db, passwordless_user, sent
    ):
        response = client.post(
            "/users/me/password-setup", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 200
        assert response.json()["message"] == "USER_PASSWORD_SETUP_SENT"
        assert len(sent) == 1
        assert sent[0]["to"] == passwordless_user.email
        assert 'href="http://localhost:4200/reset-password/' in sent[0]["html"]
        token = _link_token(sent[0], "reset-password")

        reset = client.post(
            "/auth/reset-password",
            json={"token": token, "newPassword": "Sup3r-Secret-pw"},
        )

        assert reset.status_code == 200
        login = client.post(
            "/auth/login",
            json={"email": passwordless_user.email, "password": "Sup3r-Secret-pw"},
        )
        assert login.status_code == 200

    def test_stores_the_token_hashed_for_an_hour(
        self, client, test_db, passwordless_user, sent
    ):
        client.post("/users/me/password-setup", headers=_bearer(passwordless_user))

        token = _link_token(sent[0], "reset-password")
        test_db.expire_all()
        stored = test_db.get(User, passwordless_user.id)
        assert stored.password_reset_token == hash_one_time_token(token)
        remaining = stored.password_reset_expires_at - datetime.now(UTC)
        assert timedelta(minutes=55) < remaining <= timedelta(hours=1)

    def test_refused_when_a_password_exists(self, client, test_db, test_user, sent):
        response = client.post("/users/me/password-setup", headers=_bearer(test_user))

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_PASSWORD_ALREADY_SET"
        assert sent == []
        test_db.expire_all()
        assert test_db.get(User, test_user.id).password_reset_token is None

    def test_unproven_account_is_told_what_setting_a_password_removes(
        self, client, unproven_user, sent
    ):
        response = client.post(
            "/users/me/password-setup", headers=_bearer(unproven_user)
        )

        assert response.status_code == 200
        removes = email_service.TRANSLATIONS["en"]["set_password"]["removes_text"]
        assert removes.format(removes="GitHub") in sent[0]["html"]
        assert removes.format(removes="GitHub") in sent[0]["text"]

    def test_unproven_account_with_two_identities_names_both(
        self, client, test_db, unproven_user, sent
    ):
        unproven_user.oauth_accounts.append(_identity(OAuthProvider.GOOGLE))
        test_db.commit()

        client.post("/users/me/password-setup", headers=_bearer(unproven_user))

        removes = email_service.TRANSLATIONS["en"]["set_password"]["removes_text"]
        assert removes.format(removes="Google, GitHub") in sent[0]["text"]

    def test_proven_account_is_not_told_anything_is_removed(
        self, client, test_db, passwordless_user, sent
    ):
        passwordless_user.oauth_accounts.append(_identity(OAuthProvider.GITHUB))
        test_db.commit()

        client.post("/users/me/password-setup", headers=_bearer(passwordless_user))

        assert "GitHub" not in sent[0]["html"]
        assert "GitHub" not in sent[0]["text"]

    def test_polish_account_gets_a_polish_email(
        self, client, test_db, passwordless_user, sent
    ):
        passwordless_user.language = "pl"
        test_db.commit()

        client.post("/users/me/password-setup", headers=_bearer(passwordless_user))

        assert (
            sent[0]["subject"]
            == email_service.TRANSLATIONS["pl"]["set_password"]["subject"]
        )

    def test_answers_success_when_the_email_cannot_be_sent(
        self, client, passwordless_user, monkeypatch
    ):
        def fail(*args, **kwargs):
            raise RuntimeError("smtp down")

        monkeypatch.setattr(users_routes, "send_set_password_email", fail)

        response = client.post(
            "/users/me/password-setup", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 200
        assert response.json()["message"] == "USER_PASSWORD_SETUP_SENT"

    def test_requires_sign_in(self, client, sent):
        assert client.post("/users/me/password-setup").status_code == 401
        assert sent == []

    def test_refused_for_unverified_user(
        self, client, test_db, passwordless_user, sent
    ):
        passwordless_user.is_verified = False
        test_db.commit()

        response = client.post(
            "/users/me/password-setup", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 403
        assert sent == []


# =============================================================================
# POST /users/me/deletion-request
# =============================================================================


class TestDeletionRequest:
    def test_sends_a_link_and_deletes_nothing(
        self, client, test_db, passwordless_user, sent
    ):
        response = client.post(
            "/users/me/deletion-request", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 200
        assert response.json()["message"] == "USER_DELETION_EMAIL_SENT"
        assert len(sent) == 1
        assert sent[0]["to"] == passwordless_user.email
        assert 'href="http://localhost:4200/delete-account/' in sent[0]["html"]
        token = _link_token(sent[0], "delete-account")
        test_db.expire_all()
        stored = test_db.get(User, passwordless_user.id)
        assert stored is not None
        assert stored.account_deletion_token == hash_one_time_token(token)
        assert token not in stored.account_deletion_token  # only the hash is kept

    def test_the_link_is_valid_for_an_hour(
        self, client, test_db, passwordless_user, sent
    ):
        client.post("/users/me/deletion-request", headers=_bearer(passwordless_user))

        test_db.expire_all()
        stored = test_db.get(User, passwordless_user.id)
        remaining = stored.account_deletion_expires_at - datetime.now(UTC)
        assert timedelta(minutes=55) < remaining <= timedelta(hours=1)

    def test_refused_for_an_account_with_a_password(
        self, client, test_db, test_user, sent
    ):
        response = client.post("/users/me/deletion-request", headers=_bearer(test_user))

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_DELETE_WITH_PASSWORD"
        assert sent == []
        test_db.expire_all()
        stored = test_db.get(User, test_user.id)
        assert stored.account_deletion_token is None
        assert stored.account_deletion_expires_at is None

    def test_a_new_request_replaces_the_old_link(self, client, passwordless_user, sent):
        headers = _bearer(passwordless_user)
        client.post("/users/me/deletion-request", headers=headers)
        client.post("/users/me/deletion-request", headers=headers)
        first, second = (_link_token(m, "delete-account") for m in sent)

        assert first != second
        old = client.post(DELETION_PATH, json={"token": first})
        assert old.status_code == 400
        assert client.post(DELETION_PATH, json={"token": second}).status_code == 200

    def test_answers_success_when_the_email_cannot_be_sent(
        self, client, passwordless_user, monkeypatch
    ):
        def fail(*args, **kwargs):
            raise RuntimeError("smtp down")

        monkeypatch.setattr(users_routes, "send_account_deletion_email", fail)

        response = client.post(
            "/users/me/deletion-request", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 200
        assert response.json()["message"] == "USER_DELETION_EMAIL_SENT"

    def test_polish_account_gets_a_polish_email(
        self, client, test_db, passwordless_user, sent
    ):
        passwordless_user.language = "pl"
        test_db.commit()

        client.post("/users/me/deletion-request", headers=_bearer(passwordless_user))

        subject = email_service.TRANSLATIONS["pl"]["account_deletion"]["subject"]
        assert sent[0]["subject"] == subject

    def test_requires_sign_in(self, client, sent):
        assert client.post("/users/me/deletion-request").status_code == 401
        assert sent == []

    def test_refused_for_unverified_user(
        self, client, test_db, passwordless_user, sent
    ):
        passwordless_user.is_verified = False
        test_db.commit()

        response = client.post(
            "/users/me/deletion-request", headers=_bearer(passwordless_user)
        )

        assert response.status_code == 403
        assert sent == []


# =============================================================================
# POST /auth/confirm-account-deletion
# =============================================================================


class TestConfirmAccountDeletion:
    def test_deletes_the_account_and_its_data(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        user_id = passwordless_user.id
        token = _store_deletion_token(test_db, passwordless_user)
        test_db.add(Todo(title="Buy milk", user_id=user_id))
        passwordless_user.oauth_accounts.append(_identity(OAuthProvider.GITHUB))
        test_db.commit()
        issue_refresh_token(test_db, user_id)

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 200
        assert response.json()["message"] == "USER_ACCOUNT_DELETED"
        test_db.expire_all()
        assert test_db.get(User, user_id) is None
        assert test_db.query(Todo).filter(Todo.user_id == user_id).count() == 0
        assert test_db.query(OAuthAccount).count() == 0
        assert (
            test_db.query(RefreshToken).filter(RefreshToken.user_id == user_id).count()
            == 0
        )
        assert uploads_removed == [user_id]

    def test_works_without_signing_in(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 200

    def test_the_old_access_token_stops_working(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        headers = _bearer(passwordless_user)
        token = _store_deletion_token(test_db, passwordless_user)
        client.post(DELETION_PATH, json={"token": token})

        assert client.get("/auth/me", headers=headers).status_code == 401

    def test_unknown_token_is_refused(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        _store_deletion_token(test_db, passwordless_user)

        response = client.post(DELETION_PATH, json={"token": "something-else"})

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_INVALID_DELETION_TOKEN"
        test_db.expire_all()
        assert test_db.get(User, passwordless_user.id) is not None
        assert uploads_removed == []

    def test_expired_token_is_refused(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(
            test_db, passwordless_user, expires_in=timedelta(seconds=-1)
        )

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "USER_INVALID_DELETION_TOKEN"
        test_db.expire_all()
        assert test_db.get(User, passwordless_user.id) is not None

    def test_a_token_works_once(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)

        first = client.post(DELETION_PATH, json={"token": token})
        second = client.post(DELETION_PATH, json={"token": token})

        assert first.status_code == 200
        assert second.status_code == 400
        assert second.json()["detail"]["messageCode"] == "USER_INVALID_DELETION_TOKEN"

    def test_a_password_set_after_the_request_voids_the_link(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)
        passwordless_user.hashed_password = auth_service.hash_password(
            "testpassword123"
        )
        test_db.commit()

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 400
        # Same answer as for an unknown token
        assert response.json()["detail"]["messageCode"] == "USER_INVALID_DELETION_TOKEN"
        test_db.expire_all()
        assert test_db.get(User, passwordless_user.id) is not None
        assert uploads_removed == []

    def test_does_not_delete_another_user(
        self, client, test_db, passwordless_user, second_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)

        client.post(DELETION_PATH, json={"token": token})

        test_db.expire_all()
        assert test_db.get(User, second_user.id) is not None

    def test_does_not_clear_another_users_refresh_cookie(
        self, client, test_db, passwordless_user, second_user, uploads_removed
    ):
        deleted_id = passwordless_user.id
        token = _store_deletion_token(test_db, passwordless_user)
        others_cookie = issue_refresh_token(test_db, second_user.id)
        client.cookies.clear()
        client.cookies.set(auth_routes.REFRESH_COOKIE_NAME, others_cookie, path="/auth")

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 200
        test_db.expire_all()
        assert test_db.get(User, deleted_id) is None
        set_cookies = response.headers.get_list("set-cookie")
        assert not [c for c in set_cookies if c.startswith("refresh_token=")]
        # The other user's session is intact
        refreshed = client.post("/auth/refresh")
        assert refreshed.status_code == 200
        assert refreshed.json()["accessToken"]

    def test_clears_the_deleted_users_own_refresh_cookie(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)
        own_cookie = issue_refresh_token(test_db, passwordless_user.id)
        client.cookies.clear()
        client.cookies.set(auth_routes.REFRESH_COOKIE_NAME, own_cookie, path="/auth")

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 200
        cleared = [
            c
            for c in response.headers.get_list("set-cookie")
            if c.startswith("refresh_token=")
        ]
        assert len(cleared) == 1
        assert "max-age=0" in cleared[0].lower()

    def test_an_unknown_refresh_cookie_is_left_alone(
        self, client, test_db, passwordless_user, uploads_removed
    ):
        token = _store_deletion_token(test_db, passwordless_user)
        client.cookies.clear()
        client.cookies.set(auth_routes.REFRESH_COOKIE_NAME, "not-a-token", path="/auth")

        response = client.post(DELETION_PATH, json={"token": token})

        assert response.status_code == 200
        assert not [
            c
            for c in response.headers.get_list("set-cookie")
            if c.startswith("refresh_token=")
        ]

    def test_requires_a_token(self, client):
        assert client.post(DELETION_PATH, json={}).status_code == 422


# =============================================================================
# Rate limiting
# =============================================================================


def test_email_sending_routes_are_limited_per_user(test_user, second_user):
    # TESTING=1 switches limiting off, so check the key the limiter would use.
    def key(user: User) -> str:
        request = Request(
            {
                "type": "http",
                "headers": [
                    (name.lower().encode(), value.encode())
                    for name, value in _bearer(user).items()
                ],
                "client": ("10.0.0.1", 1234),
            }
        )
        return users_routes.limiter._key_func(request)

    assert key(test_user) == f"user:{test_user.id}"
    assert key(test_user) != key(second_user)
