"""
Tests for the "proven email" rule.

An account can be verified without anyone having proven the mailbox to this
app. The first real proof removes every way in that was added before it.
"""

from datetime import UTC, datetime, timedelta

import pytest

from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.push_subscription import PushSubscription
from models.todo import Todo
from models.user import User
from routes import auth as auth_routes
from services import account_proof
from services.account_proof import mark_email_proven, prove_email
from services.auth_service import (
    hash_one_time_token,
    hash_password,
    issue_refresh_token,
    verify_password,
)

OLD_PASSWORD = "strangerpass123"
NEW_PASSWORD = "ownerpass123"


def _add_access(db, user: User) -> None:
    """Give an account every kind of access and pending link it can hold."""
    issue_refresh_token(db, user.id)
    db.add(
        PushSubscription(
            user_id=user.id,
            endpoint=f"https://fcm.googleapis.com/fcm/send/{user.id}",
            p256dh="key",
            auth="secret",
        )
    )
    db.add(Todo(title="Keep me", user_id=user.id))
    in_an_hour = datetime.now(UTC) + timedelta(hours=1)
    user.password_reset_token = hash_one_time_token(f"reset-{user.id}")
    user.password_reset_expires_at = in_an_hour
    user.email_verification_token = hash_one_time_token(f"verify-{user.id}")
    user.email_verification_expires_at = in_an_hour
    user.account_deletion_token = hash_one_time_token(f"delete-{user.id}")
    user.account_deletion_expires_at = in_an_hour
    db.commit()


def _assert_access_intact(user: User) -> None:
    assert [a.provider for a in user.oauth_accounts] == [OAuthProvider.GITHUB]
    assert len(user.push_subscriptions) == 1
    assert [t.revoked_at for t in user.refresh_tokens] == [None]
    assert user.password_reset_token and user.password_reset_expires_at
    assert user.email_verification_token and user.email_verification_expires_at
    assert user.account_deletion_token and user.account_deletion_expires_at


def _reset_password(client, user: User):
    """Use the reset link that `_add_access` stored for the account."""
    return client.post(
        "/auth/reset-password",
        json={"token": f"reset-{user.id}", "new_password": NEW_PASSWORD},
    )


def _login(client, email: str, password: str):
    return client.post("/auth/login", json={"email": email, "password": password})


@pytest.fixture
def proven_user(test_db, test_user):
    """An account with a proven email, a password and a linked identity."""
    test_user.oauth_accounts.append(
        OAuthAccount(
            provider=OAuthProvider.GITHUB, subject="67890", email=test_user.email
        )
    )
    test_db.commit()
    return test_user


def test_first_proof_removes_earlier_access(test_db, unproven_user):
    unproven_user.hashed_password = hash_password(OLD_PASSWORD)
    unproven_user.is_verified = False
    _add_access(test_db, unproven_user)

    removed = prove_email(test_db, unproven_user, keep_password=False)
    test_db.commit()

    assert removed == [OAuthProvider.GITHUB]
    assert unproven_user.hashed_password is None
    assert unproven_user.oauth_accounts == []
    assert unproven_user.push_subscriptions == []
    assert len(unproven_user.refresh_tokens) == 1
    assert all(t.revoked_at for t in unproven_user.refresh_tokens)
    assert unproven_user.password_reset_token is None
    assert unproven_user.password_reset_expires_at is None
    assert unproven_user.email_verification_token is None
    assert unproven_user.email_verification_expires_at is None
    assert unproven_user.account_deletion_token is None
    assert unproven_user.account_deletion_expires_at is None
    assert unproven_user.is_verified
    assert unproven_user.email_proven_at
    assert len(unproven_user.todos) == 1  # data stays


def test_first_proof_can_keep_the_password(test_db, unproven_user):
    unproven_user.hashed_password = hash_password(NEW_PASSWORD)
    test_db.commit()

    prove_email(test_db, unproven_user, keep_password=True)
    test_db.commit()

    assert verify_password(NEW_PASSWORD, unproven_user.hashed_password)


def test_first_proof_names_every_removed_provider(test_db, unproven_user):
    unproven_user.oauth_accounts.append(
        OAuthAccount(
            provider=OAuthProvider.GOOGLE, subject="g-1", email=unproven_user.email
        )
    )
    test_db.commit()

    removed = prove_email(test_db, unproven_user, keep_password=False)

    assert removed == [OAuthProvider.GOOGLE, OAuthProvider.GITHUB]


def test_first_proof_leaves_committing_to_the_caller(test_db, unproven_user):
    unproven_user.hashed_password = hash_password(OLD_PASSWORD)
    _add_access(test_db, unproven_user)

    prove_email(test_db, unproven_user, keep_password=False)
    # Flushed, so a caller can link the same provider again in this transaction
    assert test_db.query(OAuthAccount).count() == 0
    test_db.rollback()

    _assert_access_intact(unproven_user)
    assert unproven_user.hashed_password
    assert unproven_user.email_proven_at is None


def test_first_proof_leaves_other_accounts_alone(test_db, unproven_user, proven_user):
    _add_access(test_db, proven_user)

    prove_email(test_db, unproven_user, keep_password=False)
    test_db.commit()

    _assert_access_intact(proven_user)


def test_proven_account_is_untouched(test_db, proven_user):
    _add_access(test_db, proven_user)
    proven_at = proven_user.email_proven_at

    assert prove_email(test_db, proven_user, keep_password=False) == []
    test_db.commit()

    assert proven_user.hashed_password
    assert len(proven_user.oauth_accounts) == 1
    _assert_access_intact(proven_user)
    assert proven_user.email_proven_at == proven_at


def test_mark_email_proven_removes_nothing(test_db, unproven_user):
    _add_access(test_db, unproven_user)

    mark_email_proven(unproven_user)
    test_db.commit()
    proven_at = unproven_user.email_proven_at

    assert proven_at
    _assert_access_intact(unproven_user)

    mark_email_proven(unproven_user)

    assert unproven_user.email_proven_at == proven_at


def test_reset_on_unproven_account_removes_earlier_access(
    client, test_db, unproven_user
):
    unproven_user.hashed_password = hash_password(OLD_PASSWORD)
    _add_access(test_db, unproven_user)

    response = _reset_password(client, unproven_user)

    assert response.status_code == 200
    assert response.json() == {
        "message": "AUTH_PASSWORD_RESET_SUCCESS",
        "removedProviders": ["github"],
    }
    test_db.expire_all()
    assert unproven_user.oauth_accounts == []
    assert unproven_user.push_subscriptions == []
    assert all(t.revoked_at for t in unproven_user.refresh_tokens)
    assert unproven_user.account_deletion_token is None
    assert unproven_user.email_proven_at
    assert len(unproven_user.todos) == 1
    assert _login(client, unproven_user.email, OLD_PASSWORD).status_code == 401
    assert _login(client, unproven_user.email, NEW_PASSWORD).status_code == 200


def test_reset_on_proven_account_keeps_the_identity(client, test_db, proven_user):
    _add_access(test_db, proven_user)

    response = _reset_password(client, proven_user)

    assert response.status_code == 200
    assert response.json()["removedProviders"] == []
    test_db.expire_all()
    assert len(proven_user.oauth_accounts) == 1
    assert len(proven_user.push_subscriptions) == 1
    # As before this rule: a reset still ends every session
    assert all(t.revoked_at for t in proven_user.refresh_tokens)
    assert _login(client, proven_user.email, NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize(
    ("account", "module", "failing_step"),
    [
        # Last step of the proof, after the identities and password are gone
        ("unproven_user", account_proof, "mark_email_proven"),
        # After the proof is flushed, right where the reset commits
        ("unproven_user", auth_routes, "revoke_all_refresh_tokens_for_user"),
        ("proven_user", auth_routes, "revoke_all_refresh_tokens_for_user"),
    ],
)
def test_failed_reset_changes_nothing(
    request, client, test_db, monkeypatch, account, module, failing_step
):
    user = request.getfixturevalue(account)
    user.hashed_password = hash_password(OLD_PASSWORD)
    _add_access(test_db, user)
    proven_at = user.email_proven_at
    session_version = user.session_version

    def fail(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(module, failing_step, fail)

    with pytest.raises(RuntimeError, match="boom"):
        _reset_password(client, user)

    test_db.expire_all()
    assert verify_password(OLD_PASSWORD, user.hashed_password)
    assert user.email_proven_at == proven_at
    assert user.session_version == session_version
    _assert_access_intact(user)


def test_finish_sign_up_link_proves_the_email(client, test_db, monkeypatch):
    sent = []
    monkeypatch.setattr(
        auth_routes,
        "send_finish_sign_up_email",
        lambda to_email, token, hours, language="en": sent.append(token),
    )
    user = User(
        email="abandoned@example.com",
        hashed_password=hash_password(OLD_PASSWORD),
        is_verified=False,
    )
    test_db.add(user)
    test_db.commit()
    client.post("/auth/register", json={"email": user.email, "password": NEW_PASSWORD})

    response = client.post(
        "/auth/reset-password",
        json={"token": sent[0], "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 200
    assert response.json()["removedProviders"] == []
    test_db.expire_all()
    assert user.email_proven_at
    assert _login(client, user.email, NEW_PASSWORD).status_code == 200


def test_verification_link_proves_the_email_and_keeps_the_password(client, test_db):
    user = User(
        email="new@example.com",
        hashed_password=hash_password(NEW_PASSWORD),
        is_verified=False,
        email_verification_token=hash_one_time_token("verify_me"),
        email_verification_expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    test_db.add(user)
    test_db.commit()

    response = client.get("/auth/verify-email/verify_me")

    assert response.status_code == 200
    test_db.expire_all()
    assert user.email_proven_at
    assert verify_password(NEW_PASSWORD, user.hashed_password)
    assert _login(client, user.email, NEW_PASSWORD).status_code == 200
