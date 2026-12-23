"""
Tests for Authentication API endpoints.

These tests verify that our authentication system works correctly:
- POST /auth/register - register new user
- POST /auth/login - login user
- POST /auth/refresh - refresh access token
- POST /auth/forgot-password - request password reset
- POST /auth/reset-password - reset password
- GET /auth/me - get current user info
- GET /auth/health - health check including the database
"""

import asyncio
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from config.database import get_db
from models.user import User
from routes import auth
from services.auth_service import (
    create_access_token,
    hash_one_time_token,
    hash_password,
    verify_token,
)

# Cookie name must match the constant in routes/auth.py
REFRESH_COOKIE_NAME = "refresh_token"


class TestAuthAPI:
    """Test the Authentication REST API endpoints."""

    def test_health_check(self, client: TestClient, test_user: User):
        """Test GET /auth/health queries the database and reports healthy."""
        response = client.get("/auth/health")

        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}

    def test_health_check_database_down(self, client: TestClient):
        """Test GET /auth/health returns 503 when the database query fails."""
        from main import app

        class BrokenSession:
            def query(self, *args):
                raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        app.dependency_overrides[get_db] = lambda: BrokenSession()

        response = client.get("/auth/health")

        assert response.status_code == 503
        assert response.json()["detail"]["messageCode"] == "HEALTH_DATABASE_UNAVAILABLE"

    def test_register_user(self, client: TestClient):
        """Test POST /auth/register creates a new user."""
        user_data = {"email": "newuser@example.com", "password": "securepass123"}

        response = client.post("/auth/register", json=user_data)

        assert response.status_code == 201
        data = response.json()

        assert data["email"] == "newuser@example.com"
        assert data["id"] is not None
        assert data["isActive"]
        assert not data["isVerified"]
        assert "hashed_password" not in data  # Password should not be in response

    def test_register_duplicate_email(self, client: TestClient, test_user):
        """Test POST /auth/register rejects duplicate email."""
        user_data = {"email": test_user.email, "password": "anotherpassword123"}

        response = client.post("/auth/register", json=user_data)

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_EMAIL_ALREADY_REGISTERED"

    def test_register_invalid_password(self, client: TestClient):
        """Test POST /auth/register rejects short password."""
        user_data = {
            "email": "user@example.com",
            "password": "short",  # Less than 8 characters
        }

        response = client.post("/auth/register", json=user_data)

        assert response.status_code == 422  # Validation error

    def test_register_invalid_email(self, client: TestClient):
        """Test POST /auth/register rejects invalid email."""
        user_data = {"email": "notanemail", "password": "validpass123"}

        response = client.post("/auth/register", json=user_data)

        assert response.status_code == 422  # Validation error

    def test_login_success(self, client: TestClient, test_user):
        """Test POST /auth/login with correct credentials."""
        login_data = {
            "username": test_user.email,  # OAuth2 uses username field
            "password": "testpassword123",
        }

        response = client.post("/auth/login", data=login_data)

        assert response.status_code == 200
        data = response.json()

        # Access token is in the body; refresh token is now an HttpOnly cookie.
        assert "accessToken" in data
        assert "refreshToken" not in data
        assert data["tokenType"] == "bearer"
        assert len(data["accessToken"]) > 0
        assert REFRESH_COOKIE_NAME in response.cookies

    def test_login_json_endpoint(self, client: TestClient, test_user):
        """Test POST /auth/login with JSON payload (instead of form data)."""
        login_data = {"email": test_user.email, "password": "testpassword123"}

        response = client.post("/auth/login", json=login_data)

        assert response.status_code == 200
        data = response.json()

        assert "accessToken" in data
        assert "refreshToken" not in data
        assert data["tokenType"] == "bearer"
        assert REFRESH_COOKIE_NAME in response.cookies

    def test_login_wrong_password(self, client: TestClient, test_user):
        """Test POST /auth/login with wrong password."""
        login_data = {"username": test_user.email, "password": "wrongpassword"}

        response = client.post("/auth/login", data=login_data)

        assert response.status_code == 401
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_CREDENTIALS"

    def test_login_nonexistent_user(self, client: TestClient):
        """Test POST /auth/login with non-existent user."""
        login_data = {
            "username": "nonexistent@example.com",
            "password": "somepassword123",
        }

        response = client.post("/auth/login", data=login_data)

        assert response.status_code == 401

    def test_login_inactive_user(self, client: TestClient, test_db: Session):
        """Test POST /auth/login with inactive user."""
        # Create inactive user
        inactive_user = User(
            email="inactive@example.com",
            hashed_password=hash_password("password123"),
            is_active=False,
            is_verified=True,
        )
        test_db.add(inactive_user)
        test_db.commit()

        login_data = {"username": inactive_user.email, "password": "password123"}

        response = client.post("/auth/login", data=login_data)

        assert response.status_code == 403
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INACTIVE_USER"

    def test_get_current_user(self, authenticated_client: TestClient):
        """Test GET /auth/me returns current user info."""
        response = authenticated_client.get("/auth/me")

        assert response.status_code == 200
        data = response.json()

        assert "email" in data
        assert "id" in data
        assert "isActive" in data
        assert "isVerified" in data
        assert "hashed_password" not in data

    def test_get_current_user_unauthorized(self, client: TestClient):
        """Test GET /auth/me without token returns 401."""
        response = client.get("/auth/me")

        assert response.status_code == 401

    def test_refresh_token(self, client: TestClient, test_user):
        """Test POST /auth/refresh with valid refresh token cookie."""
        login_response = client.post(
            "/auth/login",
            data={"username": test_user.email, "password": "testpassword123"},
        )
        assert login_response.status_code == 200

        response = client.post("/auth/refresh")

        assert response.status_code == 200
        data = response.json()

        # New access token in body, rotated refresh token in cookie
        assert "accessToken" in data
        assert "refreshToken" not in data
        assert data["tokenType"] == "bearer"
        assert REFRESH_COOKIE_NAME in response.cookies
        # Rotation issues a new token, distinct from the one used to log in.
        assert (
            response.cookies[REFRESH_COOKIE_NAME]
            != login_response.cookies[REFRESH_COOKIE_NAME]
        )

    def test_refresh_token_missing_cookie(self, client: TestClient):
        """Test POST /auth/refresh with no cookie returns 401."""
        response = client.post("/auth/refresh")

        assert response.status_code == 401
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_REFRESH_TOKEN"

    def test_refresh_token_invalid(self, client: TestClient):
        """Test POST /auth/refresh with invalid token cookie."""
        client.cookies.set(REFRESH_COOKIE_NAME, "invalid_token", path="/auth")
        response = client.post("/auth/refresh")

        assert response.status_code == 401
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_REFRESH_TOKEN"

    def test_refresh_token_reuse_revokes_whole_family(
        self, client: TestClient, test_user
    ):
        """
        Test that reusing a rotated-away refresh token revokes the entire
        session, not just the reused token - the new (still unused) token
        from the same rotation must stop working too.
        """
        login_response = client.post(
            "/auth/login",
            data={"username": test_user.email, "password": "testpassword123"},
        )
        old_token = login_response.cookies[REFRESH_COOKIE_NAME]

        client.cookies.set(REFRESH_COOKIE_NAME, old_token, path="/auth")
        rotate_response = client.post("/auth/refresh")
        assert rotate_response.status_code == 200
        new_token = rotate_response.cookies[REFRESH_COOKIE_NAME]

        # Replaying the old (already-rotated-away) token is rejected.
        # Clear first: set() adds a second cookie next to the server's one
        # instead of replacing it, and only one of the two would be read.
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, old_token, path="/auth")
        reuse_response = client.post("/auth/refresh")
        assert reuse_response.status_code == 401

        # The legitimate, never-yet-used token is now revoked too.
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, new_token, path="/auth")
        followup_response = client.post("/auth/refresh")
        assert followup_response.status_code == 401

    @staticmethod
    def _session_version(test_db, user) -> int:
        test_db.refresh(user)
        return user.session_version

    def test_refresh_token_reuse_ends_issued_access_tokens(
        self, client: TestClient, test_user, test_db
    ):
        """Whoever replayed or rotated the token loses access at once."""
        credentials = {"username": test_user.email, "password": "testpassword123"}
        login_response = client.post("/auth/login", data=credentials)
        old_token = login_response.cookies[REFRESH_COOKIE_NAME]
        rotate_response = client.post("/auth/refresh")
        assert rotate_response.status_code == 200
        issued = [
            {"Authorization": f"Bearer {response.json()['accessToken']}"}
            for response in (login_response, rotate_response)
        ]
        for headers in issued:
            assert client.get("/auth/me", headers=headers).status_code == 200

        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, old_token, path="/auth")
        assert client.post("/auth/refresh").status_code == 401

        for headers in issued:
            assert client.get("/auth/me", headers=headers).status_code == 401

        client.cookies.clear()
        fresh = client.post("/auth/login", data=credentials).json()["accessToken"]
        headers = {"Authorization": f"Bearer {fresh}"}
        assert client.get("/auth/me", headers=headers).status_code == 200

        # The family has ended: replaying again must change nothing more
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, old_token, path="/auth")
        assert client.post("/auth/refresh").status_code == 401
        assert client.get("/auth/me", headers=headers).status_code == 200
        assert verify_token(fresh)["session_version"] == self._session_version(
            test_db, test_user
        )

    def test_replay_after_logout_leaves_other_devices_signed_in(
        self, client: TestClient, test_user, test_db
    ):
        """The session had ended already, so there is nothing left to take away."""
        credentials = {"username": test_user.email, "password": "testpassword123"}
        other_device = client.post("/auth/login", data=credentials)
        headers = {"Authorization": f"Bearer {other_device.json()['accessToken']}"}

        client.cookies.clear()
        login_response = client.post("/auth/login", data=credentials)
        logged_out_token = login_response.cookies[REFRESH_COOKIE_NAME]
        logout_response = client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {login_response.json()['accessToken']}"},
        )
        assert logout_response.status_code == 200
        version = self._session_version(test_db, test_user)

        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, logged_out_token, path="/auth")
        assert client.post("/auth/refresh").status_code == 401

        assert client.get("/auth/me", headers=headers).status_code == 200
        assert self._session_version(test_db, test_user) == version

    def test_logout_revokes_refresh_token_server_side(
        self, client: TestClient, test_user
    ):
        """Test that /auth/logout revokes the refresh token, not just the cookie."""
        login_response = client.post(
            "/auth/login",
            data={"username": test_user.email, "password": "testpassword123"},
        )
        refresh_token = login_response.cookies[REFRESH_COOKIE_NAME]
        access_token = login_response.json()["accessToken"]

        # No manual cookie handling: the jar sends the login cookie to
        # /auth/logout exactly like a browser would.
        logout_response = client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert logout_response.status_code == 200

        # The refresh token is now revoked server-side - replaying the raw
        # cookie value (as a thief with a copy of it would) must fail.
        client.cookies.set(REFRESH_COOKIE_NAME, refresh_token, path="/auth")
        response = client.post("/auth/refresh")
        assert response.status_code == 401

    def test_refresh_cookie_is_scoped_to_auth(self, client: TestClient, test_user):
        """The refresh cookie covers /auth (refresh + logout), not the whole API."""
        response = client.post(
            "/auth/login",
            data={"username": test_user.email, "password": "testpassword123"},
        )

        set_cookies = response.headers.get_list("set-cookie")
        current = [c for c in set_cookies if "max-age=0" not in c.lower()]
        assert len(current) == 1
        assert "path=/auth;" in current[0].lower()

    def test_access_token_with_non_numeric_sub_is_rejected(self, client: TestClient):
        """A validly signed token whose 'sub' is not a user id gets 401, not a DB error."""
        token = create_access_token(data={"sub": "not-a-number"})

        response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 401

    def test_forgot_password(self, client: TestClient, test_user):
        """Test POST /auth/forgot-password sends reset email."""
        reset_request = {"email": test_user.email}

        response = client.post("/auth/forgot-password", json=reset_request)

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "AUTH_PASSWORD_RESET_SENT"

    def test_forgot_password_nonexistent_user(self, client: TestClient):
        """Test POST /auth/forgot-password with non-existent user (should still return success)."""
        reset_request = {"email": "nonexistent@example.com"}

        response = client.post("/auth/forgot-password", json=reset_request)

        # Should still return 200 to prevent email enumeration
        assert response.status_code == 200

    def test_reset_password(self, client: TestClient, test_user, test_db: Session):
        """Test POST /auth/reset-password with valid token."""
        from services.auth_service import verify_password

        # Create reset token directly on user
        reset_token = "test_reset_token_123"
        expires_at = datetime.now(UTC) + timedelta(hours=1)

        user = test_db.query(User).filter(User.id == test_user.id).first()
        user.password_reset_token = hash_one_time_token(reset_token)
        user.password_reset_expires_at = expires_at
        test_db.commit()

        reset_data = {"token": reset_token, "new_password": "newpassword123"}

        response = client.post("/auth/reset-password", json=reset_data)

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "AUTH_PASSWORD_RESET_SUCCESS"

        # Verify token was cleared
        test_db.refresh(user)
        assert user.password_reset_token is None
        assert user.password_reset_expires_at is None

        # Verify password was changed by checking hash directly (avoids rate limiting)
        assert verify_password("newpassword123", user.hashed_password)

    def test_reset_password_invalid_token(self, client: TestClient):
        """Test POST /auth/reset-password with invalid token."""
        reset_data = {"token": "invalid_token", "new_password": "newpassword123"}

        response = client.post("/auth/reset-password", json=reset_data)

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_RESET_TOKEN"

    def test_reset_password_expired_token(
        self, client: TestClient, test_user, test_db: Session
    ):
        """Test POST /auth/reset-password with expired token."""
        # Create expired reset token
        reset_token = "expired_token_123"
        expires_at = datetime.now(UTC) - timedelta(hours=1)  # Expired

        user = test_db.query(User).filter(User.id == test_user.id).first()
        user.password_reset_token = hash_one_time_token(reset_token)
        user.password_reset_expires_at = expires_at
        test_db.commit()

        reset_data = {"token": reset_token, "new_password": "newpassword123"}

        response = client.post("/auth/reset-password", json=reset_data)

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_RESET_TOKEN"

    def test_logout(self, authenticated_client: TestClient):
        """Test POST /auth/logout clears the refresh cookie."""
        response = authenticated_client.post("/auth/logout")

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "AUTH_LOGOUT_SUCCESS"
        # FastAPI sets Max-Age=0 which causes the cookie value to be empty string
        # after deletion; verify the Set-Cookie header clears it.
        set_cookie_header = response.headers.get("set-cookie", "")
        assert REFRESH_COOKIE_NAME in set_cookie_header
        assert "max-age=0" in set_cookie_header.lower()

    def test_register_saves_verification_token(
        self, client: TestClient, test_db: Session
    ):
        """Test POST /auth/register saves verification token to database."""
        user_data = {"email": "verify@example.com", "password": "securepass123"}
        response = client.post("/auth/register", json=user_data)

        assert response.status_code == 201
        user = test_db.query(User).filter(User.email == "verify@example.com").first()
        assert user.email_verification_token is not None
        assert user.email_verification_expires_at is not None

    def test_verify_email_success(self, client: TestClient, test_db: Session):
        """Test GET /auth/verify-email/{token} verifies user."""
        # Create user with token
        user = User(
            email="unverified@example.com",
            hashed_password=hash_password("password123"),
            is_verified=False,
            email_verification_token=hash_one_time_token("test_token_123"),
            email_verification_expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        test_db.add(user)
        test_db.commit()

        response = client.get("/auth/verify-email/test_token_123")

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "AUTH_EMAIL_VERIFIED_SUCCESS"
        test_db.refresh(user)
        assert user.is_verified
        assert user.email_verification_token is None

    def test_verify_email_expired_token(self, client: TestClient, test_db: Session):
        """Test GET /auth/verify-email with expired token fails."""
        user = User(
            email="expired@example.com",
            hashed_password=hash_password("password123"),
            is_verified=False,
            email_verification_token=hash_one_time_token("expired_token"),
            email_verification_expires_at=datetime.now(UTC) - timedelta(hours=1),
        )
        test_db.add(user)
        test_db.commit()

        response = client.get("/auth/verify-email/expired_token")

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_VERIFICATION_TOKEN"

    def test_verify_email_invalid_token(self, client: TestClient):
        """Test GET /auth/verify-email with invalid token fails."""
        response = client.get("/auth/verify-email/nonexistent_token")
        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_INVALID_VERIFICATION_TOKEN"

    def test_login_unverified_user_fails(self, client: TestClient, test_db: Session):
        """Test POST /auth/login fails for unverified user."""
        # Create unverified user
        email = "unverified_login@example.com"
        password = "password123"
        user = User(
            email=email,
            hashed_password=hash_password(password),
            is_active=True,
            is_verified=False,
        )
        test_db.add(user)
        test_db.commit()

        login_data = {"email": email, "password": password}
        response = client.post("/auth/login", json=login_data)

        assert response.status_code == 403
        data = response.json()
        assert data["detail"]["messageCode"] == "AUTH_EMAIL_NOT_VERIFIED"


class TestUnverifiedAccountRecovery:
    """An unverified account must never become a dead end for its owner."""

    @staticmethod
    def _unverified_user(test_db: Session, verification_expires_at) -> User:
        user = User(
            email="squatted@example.com",
            hashed_password=hash_password("attackerpass123"),
            is_active=True,
            is_verified=False,
            language="en",
            email_verification_token=hash_one_time_token("old_token"),
            email_verification_expires_at=verification_expires_at,
        )
        test_db.add(user)
        test_db.commit()
        test_db.refresh(user)
        return user

    @staticmethod
    def _capture_emails(monkeypatch) -> list[dict]:
        from routes import auth as auth_routes

        sent: list[dict] = []

        def capture(kind):
            def fake_send(to_email, token, expires_in_hours, language="en"):
                sent.append(
                    {"kind": kind, "to": to_email, "token": token, "language": language}
                )
                return True

            return fake_send

        for kind in ("verification", "finish_sign_up"):
            monkeypatch.setattr(auth_routes, f"send_{kind}_email", capture(kind))
        return sent

    def test_register_over_expired_unverified_account_sends_finish_link(
        self, client: TestClient, test_db: Session, monkeypatch
    ):
        """Registering again must not set a password without proof of the mailbox."""
        from services.auth_service import verify_password

        sent = self._capture_emails(monkeypatch)
        user = self._unverified_user(test_db, datetime.now(UTC) - timedelta(minutes=1))

        response = client.post(
            "/auth/register",
            json={
                "email": "squatted@example.com",
                "password": "ownerpass123",
                "language": "pl",
            },
        )

        assert response.status_code == 201
        # The answer is built from the request: nothing of the stored account.
        body = response.json()
        assert body["id"] != user.id
        assert body["email"] == "squatted@example.com"
        assert body["language"] == "pl"
        assert not body["isVerified"]
        assert datetime.fromisoformat(body["createdAt"]) > user.created_at
        test_db.refresh(user)
        assert verify_password("attackerpass123", user.hashed_password)
        assert user.language == "en"
        assert [(mail["kind"], mail["to"], mail["language"]) for mail in sent] == [
            ("finish_sign_up", "squatted@example.com", "en")
        ]

        finished = client.post(
            "/auth/reset-password",
            json={"token": sent[0]["token"], "new_password": "chosenpass123"},
        )

        assert finished.status_code == 200
        login = client.post(
            "/auth/login",
            json={"email": "squatted@example.com", "password": "chosenpass123"},
        )
        assert login.status_code == 200

    def test_register_over_pending_unverified_account_is_rejected(
        self, client: TestClient, test_db: Session, monkeypatch
    ):
        """While a link is still valid, nobody can replace the pending sign-up."""
        sent = self._capture_emails(monkeypatch)
        self._unverified_user(test_db, datetime.now(UTC) + timedelta(hours=1))

        response = client.post(
            "/auth/register",
            json={"email": "squatted@example.com", "password": "ownerpass123"},
        )

        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == (
            "AUTH_EMAIL_ALREADY_REGISTERED"
        )
        assert sent == []

    def test_repeated_registration_does_not_resend_a_pending_finish_link(
        self, client: TestClient, test_db: Session, monkeypatch
    ):
        """Registering again and again must not flood the mailbox."""
        sent = self._capture_emails(monkeypatch)
        user = self._unverified_user(test_db, None)
        sign_up = {"email": "squatted@example.com", "password": "ownerpass123"}

        first = client.post("/auth/register", json=sign_up)
        second = client.post("/auth/register", json=sign_up)

        assert first.status_code == second.status_code == 201
        assert len(sent) == 1
        test_db.refresh(user)
        assert user.password_reset_token == hash_one_time_token(sent[0]["token"])

        user.password_reset_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        test_db.commit()
        client.post("/auth/register", json=sign_up)

        assert len(sent) == 2

    def test_register_over_unverified_account_without_link_sends_finish_link(
        self, client: TestClient, test_db: Session, monkeypatch
    ):
        """An unverified account with no pending link counts as expired."""
        sent = self._capture_emails(monkeypatch)
        self._unverified_user(test_db, None)

        response = client.post(
            "/auth/register",
            json={"email": "squatted@example.com", "password": "ownerpass123"},
        )

        assert response.status_code == 201
        assert [mail["kind"] for mail in sent] == ["finish_sign_up"]

    def test_reset_password_verifies_the_email(
        self, client: TestClient, test_db: Session
    ):
        """A valid reset link proves the mailbox, so the account becomes usable."""
        user = self._unverified_user(test_db, datetime.now(UTC) - timedelta(minutes=1))
        user.password_reset_token = hash_one_time_token("reset_token")
        user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
        test_db.commit()

        response = client.post(
            "/auth/reset-password",
            json={"token": "reset_token", "new_password": "ownerpass123"},
        )

        assert response.status_code == 200
        test_db.refresh(user)
        assert user.is_verified
        assert user.email_verification_token is None
        assert user.email_verification_expires_at is None

        login = client.post(
            "/auth/login",
            json={"email": "squatted@example.com", "password": "ownerpass123"},
        )
        assert login.status_code == 200


def test_password_check_runs_off_event_loop(client, test_user, monkeypatch):
    original = auth.authenticate_user

    def check_thread(*args):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return original(*args)
        raise AssertionError("Password verification blocked the event loop")

    monkeypatch.setattr(auth, "authenticate_user", check_thread)
    response = client.post(
        "/auth/login", json={"email": test_user.email, "password": "testpassword123"}
    )
    assert response.status_code == 200
