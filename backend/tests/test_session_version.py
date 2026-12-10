"""
Tests for the session version: access tokens issued before a password reset or
the first proof of the mailbox stop working at once.
"""

from datetime import UTC, datetime, timedelta

import pytest

from models.push_subscription import PushSubscription
from services import push_service
from services.account_proof import prove_email
from services.auth_service import (
    create_access_token,
    hash_one_time_token,
    issue_refresh_token,
)

PASSWORD = "testpassword123"
NEW_PASSWORD = "ownerpass123"
SUBSCRIPTION = {
    "endpoint": "https://fcm.googleapis.com/fcm/send/stranger",
    "keys": {"p256dh": "key-p256dh", "auth": "key-auth"},
}


@pytest.fixture(autouse=True)
def push_on(monkeypatch):
    """Without keys the subscribe route answers 503 before checking the token."""
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "public-key")
    monkeypatch.setenv("VAPID_PRIVATE_KEY", "private-key")
    monkeypatch.setattr(push_service, "webpush_send", lambda info, data: None)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client, email: str, password: str) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["accessToken"]


def _refresh(client) -> str:
    response = client.post("/auth/refresh")
    assert response.status_code == 200
    return response.json()["accessToken"]


def _reset_password(client, db, user) -> None:
    user.password_reset_token = hash_one_time_token("reset_link")
    user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
    db.commit()
    response = client.post(
        "/auth/reset-password",
        json={"token": "reset_link", "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200


def _assert_refused(client, db, token: str) -> None:
    me = client.get("/auth/me", headers=_bearer(token))
    subscribe = client.post(
        "/push/subscriptions", json=SUBSCRIPTION, headers=_bearer(token)
    )

    # The same answer as for any invalid token
    invalid = client.get("/auth/me", headers=_bearer("nonsense"))
    for response in (me, subscribe):
        assert response.status_code == invalid.status_code == 401
        assert response.json() == invalid.json()
    assert db.query(PushSubscription).count() == 0


def test_token_from_before_a_reset_is_refused(client, test_db, test_user):
    token = _login(client, test_user.email, PASSWORD)
    assert client.get("/auth/me", headers=_bearer(token)).status_code == 200

    _reset_password(client, test_db, test_user)

    _assert_refused(client, test_db, token)


def test_every_reset_ends_the_tokens_before_it(client, test_db, test_user):
    _reset_password(client, test_db, test_user)
    token = _login(client, test_user.email, NEW_PASSWORD)

    _reset_password(client, test_db, test_user)

    _assert_refused(client, test_db, token)


def test_token_from_before_the_first_proof_is_refused(client, test_db, unproven_user):
    client.cookies.set("refresh_token", issue_refresh_token(test_db, unproven_user.id))
    token = _refresh(client)

    prove_email(test_db, unproven_user, keep_password=False)
    test_db.commit()

    _assert_refused(client, test_db, token)


def test_proving_a_proven_account_keeps_its_tokens(client, test_db, test_user):
    token = _login(client, test_user.email, PASSWORD)

    prove_email(test_db, test_user, keep_password=False)
    test_db.commit()

    assert client.get("/auth/me", headers=_bearer(token)).status_code == 200


def test_token_issued_after_a_reset_works(client, test_db, test_user):
    _reset_password(client, test_db, test_user)

    login_token = _login(client, test_user.email, NEW_PASSWORD)
    refreshed_token = _refresh(client)

    for token in (login_token, refreshed_token):
        assert client.get("/auth/me", headers=_bearer(token)).status_code == 200


def test_token_without_the_claim_works_until_the_first_bump(client, test_db, test_user):
    """Tokens issued before this was deployed."""
    token = create_access_token({"sub": test_user.id, "email": test_user.email})
    assert client.get("/auth/me", headers=_bearer(token)).status_code == 200

    _reset_password(client, test_db, test_user)

    _assert_refused(client, test_db, token)
