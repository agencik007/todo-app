"""
Tests for accounts without a password (made through a social login provider).
"""

from models.oauth_account import OAuthAccount
from models.user import User
from routes import users as users_routes
from services import auth_service


def _bearer(user: User) -> dict[str, str]:
    token = auth_service.create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_password_login_fails_for_account_without_password(client, passwordless_user):
    response = client.post(
        "/auth/login",
        json={"email": passwordless_user.email, "password": "whatever123"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["messageCode"] == "AUTH_INVALID_CREDENTIALS"


def test_login_timing_uses_dummy_hash(test_db, passwordless_user, monkeypatch):
    seen = []
    monkeypatch.setattr(
        auth_service, "verify_password", lambda p, h: seen.append(h) or True
    )

    assert auth_service.authenticate_user(test_db, passwordless_user.email, "x") is None
    assert seen == [auth_service._DUMMY_PASSWORD_HASH]


def test_me_says_account_without_password_has_none(client, passwordless_user):
    response = client.get("/auth/me", headers=_bearer(passwordless_user))

    assert response.status_code == 200
    assert response.json()["hasPassword"] is False


def test_me_says_password_account_has_one(client, test_user):
    response = client.get("/auth/me", headers=_bearer(test_user))

    assert response.status_code == 200
    assert response.json()["hasPassword"] is True


def test_account_without_password_cannot_be_deleted_by_password(
    client, test_db, passwordless_user, monkeypatch
):
    verified = []
    monkeypatch.setattr(
        users_routes, "verify_password", lambda p, h: verified.append(h) or True
    )

    response = client.request(
        "DELETE",
        "/users/me",
        json={"password": "whatever123"},
        headers=_bearer(passwordless_user),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["messageCode"] == "USER_INVALID_PASSWORD"
    assert test_db.get(User, passwordless_user.id) is not None
    assert verified == []  # there is no hash to compare with


def test_bulk_user_delete_removes_linked_accounts(test_db, unproven_user):
    assert test_db.query(OAuthAccount).count() == 1

    # Bulk delete skips the ORM cascade, so only the foreign key can do this
    test_db.query(User).delete()
    test_db.commit()

    assert test_db.query(OAuthAccount).count() == 0
