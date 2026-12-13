"""
Tests for Users API endpoints.

- DELETE /users/me - delete the current user's account
- POST /users/me/avatar, DELETE /users/me/avatar - avatar upload and removal
"""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from models.category import Category
from models.refresh_token import RefreshToken
from models.todo import Todo
from models.user import User

# Cookie name must match the constant in routes/auth.py
REFRESH_COOKIE_NAME = "refresh_token"

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff" + b"\x00" * 32


def _login(client: TestClient, email: str) -> tuple[str, str]:
    """Log in through the API and return (access token, refresh cookie)."""
    response = client.post(
        "/auth/login", data={"username": email, "password": "testpassword123"}
    )
    assert response.status_code == 200
    return response.json()["accessToken"], response.cookies[REFRESH_COOKIE_NAME]


class TestDeleteAccount:
    """Test DELETE /users/me."""

    def test_delete_account_removes_user_and_data(
        self, client: TestClient, test_user, test_db: Session
    ):
        """Deleting the account removes the user, todos, categories and refresh tokens."""
        user_id = test_user.id
        access_token, refresh_token = _login(client, test_user.email)
        headers = {"Authorization": f"Bearer {access_token}"}

        category = client.post(
            "/categories", json={"name": "Work"}, headers=headers
        ).json()
        client.post(
            "/todos",
            json={"title": "Task", "categoryId": category["id"]},
            headers=headers,
        )

        response = client.request(
            "DELETE",
            "/users/me",
            json={"password": "testpassword123"},
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["message"] == "USER_ACCOUNT_DELETED"
        assert 'refresh_token=""' in response.headers["set-cookie"]

        test_db.expire_all()
        assert test_db.get(User, user_id) is None
        assert test_db.query(Todo).filter(Todo.user_id == user_id).count() == 0
        assert test_db.query(Category).filter(Category.user_id == user_id).count() == 0
        assert (
            test_db.query(RefreshToken).filter(RefreshToken.user_id == user_id).count()
            == 0
        )

        # The old refresh token can no longer be used.
        response = client.post(
            "/auth/refresh", cookies={REFRESH_COOKIE_NAME: refresh_token}
        )
        assert response.status_code == 401

    def test_delete_account_wrong_password(
        self, client: TestClient, test_user, test_db: Session
    ):
        """A wrong password is rejected and the account stays."""
        access_token, _ = _login(client, test_user.email)

        response = client.request(
            "DELETE",
            "/users/me",
            json={"password": "wrongpassword"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 403
        assert response.json()["detail"]["messageCode"] == "USER_INVALID_PASSWORD"
        test_db.expire_all()
        assert test_db.get(User, test_user.id) is not None

    def test_delete_account_requires_password(self, client: TestClient, test_user):
        """The password field is required."""
        access_token, _ = _login(client, test_user.email)

        response = client.request(
            "DELETE",
            "/users/me",
            json={},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 422

    def test_delete_account_unauthorized(self, client: TestClient):
        """Deleting an account requires authentication."""
        response = client.request(
            "DELETE", "/users/me", json={"password": "testpassword123"}
        )

        assert response.status_code == 401


class TestUserTimezone:
    """Test PUT /users/me/timezone and PUT /users/me/email-reminders."""

    def test_timezone_defaults_to_null(self, authenticated_client: TestClient):
        """A new user has no timezone and email reminders are off."""
        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": []}
        )

        assert response.status_code == 200
        assert response.json()["timezone"] is None
        assert response.json()["emailReminders"] is False

    def test_set_timezone(self, authenticated_client: TestClient, test_db: Session):
        """A valid IANA timezone is stored and returned."""
        response = authenticated_client.put(
            "/users/me/timezone", json={"timezone": "Europe/Warsaw"}
        )

        assert response.status_code == 200
        assert response.json()["timezone"] == "Europe/Warsaw"
        test_db.expire_all()
        assert test_db.query(User).one().timezone == "Europe/Warsaw"

    def test_set_invalid_timezone(self, authenticated_client: TestClient):
        """An unknown timezone is rejected with INVALID_TIMEZONE."""
        response = authenticated_client.put(
            "/users/me/timezone", json={"timezone": "Mars/Base"}
        )

        assert response.status_code == 422
        assert response.json()["detail"]["messageCode"] == "INVALID_TIMEZONE"

    def test_toggle_email_reminders(
        self, authenticated_client: TestClient, test_db: Session
    ):
        """Email reminders default to off; enabling them is returned and stored."""
        response = authenticated_client.put(
            "/users/me/email-reminders", json={"enabled": True}
        )

        assert response.status_code == 200
        assert response.json()["emailReminders"] is True
        test_db.expire_all()
        assert test_db.query(User).one().email_reminders is True


class TestAvatarUpload:
    """Test POST and DELETE /users/me/avatar."""

    @pytest.fixture(autouse=True)
    def upload_root(self, tmp_path: Path, monkeypatch):
        """Keep uploads out of the real directory, which is a relative path."""
        monkeypatch.chdir(tmp_path)
        return tmp_path / "uploadedFiles"

    @pytest.fixture
    def signed_in(self, client: TestClient, test_user) -> TestClient:
        """A client with a real session: the route refreshes the user it loads."""
        access_token, _ = _login(client, test_user.email)
        client.headers["Authorization"] = f"Bearer {access_token}"
        return client

    @staticmethod
    def _upload(client: TestClient, content: bytes, content_type: str = "image/png"):
        return client.post(
            "/users/me/avatar", files={"file": ("../me.exe", content, content_type)}
        )

    def test_upload_stores_the_file_under_a_random_name(
        self, signed_in: TestClient, test_user, upload_root: Path
    ):
        """The extension comes from the bytes, not from the client."""
        response = self._upload(signed_in, JPEG, "image/png")

        assert response.status_code == 200
        url = response.json()["avatarUrl"]
        assert re.fullmatch(rf"/uploads/{test_user.id}/[\w-]{{22}}\.jpg", url)
        stored = list((upload_root / str(test_user.id)).iterdir())
        assert [path.name for path in stored] == [url.rsplit("/", 1)[1]]
        assert stored[0].read_bytes() == JPEG

    def test_upload_replaces_the_previous_file(
        self, signed_in: TestClient, test_user, upload_root: Path
    ):
        """Only the latest avatar stays on disk."""
        self._upload(signed_in, PNG)

        url = self._upload(signed_in, JPEG).json()["avatarUrl"]

        stored = list((upload_root / str(test_user.id)).iterdir())
        assert [path.name for path in stored] == [url.rsplit("/", 1)[1]]

    @pytest.mark.parametrize(
        ("content", "content_type", "status_code", "message_code"),
        [
            (PNG, "text/plain", 400, "USER_AVATAR_INVALID_TYPE"),
            (b"not an image", "image/png", 400, "USER_AVATAR_INVALID_EXTENSION"),
            (
                PNG + b"\x00" * (5 * 1024 * 1024 + 1 - len(PNG)),
                "image/png",
                413,
                "USER_AVATAR_TOO_LARGE",
            ),
        ],
        ids=["content-type", "signature", "size"],
    )
    def test_rejected_upload_leaves_no_file(
        self,
        signed_in: TestClient,
        upload_root: Path,
        content: bytes,
        content_type: str,
        status_code: int,
        message_code: str,
    ):
        """A rejected upload cleans up after itself."""
        response = self._upload(signed_in, content, content_type)

        assert response.status_code == status_code
        assert response.json()["detail"]["messageCode"] == message_code
        assert not [path for path in upload_root.rglob("*") if path.is_file()]

    def test_delete_avatar_removes_the_directory(
        self, signed_in: TestClient, test_user, upload_root: Path
    ):
        """Removing the avatar removes the user's upload directory."""
        self._upload(signed_in, PNG)

        response = signed_in.delete("/users/me/avatar")

        assert response.status_code == 200
        assert response.json()["message"] == "USER_AVATAR_DELETED"
        assert not (upload_root / str(test_user.id)).exists()
