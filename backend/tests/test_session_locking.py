"""
Tests for how starting, rotating and ending sessions serialize on the user row.

Nothing here depends on timing. A competing change is made from a second session
just before the lock is taken, and a lock that should be held is probed with
FOR UPDATE NOWAIT from a second session.
"""

import inspect
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.refresh_token import RefreshToken
from models.user import User
from routes import auth as auth_routes
from routes import users as users_routes
from services import account_proof, auth_service
from services.account_proof import prove_email
from services.auth_service import (
    hash_one_time_token,
    hash_password,
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
    start_password_session,
    verify_token,
)
from tests.conftest import TestingSessionLocal, test_engine

PASSWORD = "testpassword123"


def _row_is_locked(user_id: int) -> bool:
    with TestingSessionLocal() as other:
        try:
            other.query(User.id).filter(User.id == user_id).with_for_update(
                nowait=True
            ).all()
        except OperationalError:
            return True
        return False


def _before_the_lock(monkeypatch, competing_change) -> None:
    """Commit `competing_change(db)` just before the user row is first locked."""
    real_lock_user = auth_service.lock_user

    def lock_user(db, user_id):
        # Once only: the competing change may lock the user itself
        monkeypatch.setattr(auth_service, "lock_user", real_lock_user)
        with TestingSessionLocal() as other:
            competing_change(other)
            other.commit()
        return real_lock_user(db, user_id)

    monkeypatch.setattr(auth_service, "lock_user", lock_user)


@pytest.fixture
def locked_at_commit(test_user):
    """Record, for every commit, whether the test user's row was locked."""
    seen: list[bool] = []
    user_id = test_user.id

    def record(session):
        seen.append(_row_is_locked(user_id))

    event.listen(Session, "before_commit", record)
    yield seen
    event.remove(Session, "before_commit", record)


def _tokens(db) -> list[RefreshToken]:
    db.expire_all()
    return db.query(RefreshToken).order_by(RefreshToken.id).all()


def _count_commits(monkeypatch, db, then=lambda: None) -> list[None]:
    commits: list[None] = []
    real_commit = db.commit

    def commit():
        real_commit()
        commits.append(None)
        then()

    monkeypatch.setattr(db, "commit", commit)
    return commits


def _bump_session_version(user_id: int) -> None:
    with TestingSessionLocal() as other:
        other.get(User, user_id).session_version += 1
        other.commit()


def test_rotation_revokes_and_issues_in_one_commit(test_db, test_user, monkeypatch):
    raw = issue_refresh_token(test_db, test_user.id)
    commits = _count_commits(monkeypatch, test_db)

    assert rotate_refresh_token(test_db, raw) is not None

    assert len(commits) == 1
    old, new = _tokens(test_db)
    assert old.revoked_at and not new.revoked_at
    assert new.family_id == old.family_id


def test_parallel_rotations_of_one_token_both_succeed(test_db, test_user, monkeypatch):
    """Two requests with one cookie, e.g. several 401s retried at once."""
    raw = issue_refresh_token(test_db, test_user.id)
    first: list[tuple[str, str] | None] = []
    _before_the_lock(
        monkeypatch, lambda db: first.append(rotate_refresh_token(db, raw))
    )

    second = rotate_refresh_token(test_db, raw)

    assert first[0] is not None
    assert second is not None
    presented, *issued = _tokens(test_db)
    assert presented.revoked_at
    assert [t.revoked_at for t in issued] == [None, None]
    assert {t.family_id for t in issued} == {presented.family_id}
    for refresh_token, _ in (first[0], second):
        assert rotate_refresh_token(test_db, refresh_token) is not None


def test_rotation_is_refused_when_all_sessions_end_before_the_lock(
    test_db, test_user, monkeypatch
):
    """What a password reset or a first proof does."""
    raw = issue_refresh_token(test_db, test_user.id)

    def revoke_all(db):
        auth_service.revoke_active_refresh_tokens(db, test_user.id)

    _before_the_lock(monkeypatch, revoke_all)

    assert rotate_refresh_token(test_db, raw) is None

    assert not _row_is_locked(test_user.id)
    assert [t.revoked_at is not None for t in _tokens(test_db)] == [True]


def test_rotation_is_refused_after_a_logout_before_the_lock(
    test_db, test_user, monkeypatch
):
    raw = issue_refresh_token(test_db, test_user.id)
    # Signed in on another device: that family must not count, nor be touched
    issue_refresh_token(test_db, test_user.id)
    _before_the_lock(monkeypatch, lambda db: revoke_refresh_token(db, raw))

    assert rotate_refresh_token(test_db, raw) is None

    assert not _row_is_locked(test_user.id)
    assert [t.revoked_at is None for t in _tokens(test_db)] == [False, True]


def test_an_expired_token_does_not_keep_its_family_alive(
    test_db, test_user, monkeypatch
):
    raw = issue_refresh_token(test_db, test_user.id)
    family_id = _tokens(test_db)[0].family_id

    def leave_only_an_expired_sibling(db):
        revoke_refresh_token(db, raw)
        db.add(
            RefreshToken(
                user_id=test_user.id,
                token_hash=hash_one_time_token("expired_sibling"),
                family_id=family_id,
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )

    _before_the_lock(monkeypatch, leave_only_an_expired_sibling)

    assert rotate_refresh_token(test_db, raw) is None

    assert len(_tokens(test_db)) == 2


def test_reuse_with_only_an_expired_successor_keeps_access_tokens(test_db, test_user):
    """Nothing usable is revoked, so the user's access tokens stay."""
    user_id, version = test_user.id, test_user.session_version
    raw = issue_refresh_token(test_db, user_id)
    assert rotate_refresh_token(test_db, raw) is not None
    _tokens(test_db)[1].expires_at = datetime.now(UTC) - timedelta(minutes=1)
    test_db.commit()

    assert rotate_refresh_token(test_db, raw) is None

    assert not _row_is_locked(user_id)
    test_db.expire_all()
    assert test_db.get(User, user_id).session_version == version


@pytest.mark.parametrize("reason", ["expired", "inactive"])
def test_refused_rotation_releases_the_lock(test_db, test_user, reason):
    """The login route waits for this lock; it must not outlive the call."""
    raw = issue_refresh_token(test_db, test_user.id)
    if reason == "expired":
        _tokens(test_db)[0].expires_at = datetime.now(UTC) - timedelta(minutes=1)
    else:
        test_user.is_active = False
    test_db.commit()

    assert rotate_refresh_token(test_db, raw) is None

    assert not _row_is_locked(test_user.id)


@pytest.mark.parametrize(
    "new_hash", [hash_password("changed123"), None], ids=["reset", "first_proof"]
)
def test_login_issues_nothing_once_the_password_has_changed(
    client, test_db, test_user, monkeypatch, new_hash
):
    """Changed by a reset, or dropped by a first proof, after it was verified."""

    def change_password(db):
        db.get(User, test_user.id).hashed_password = new_hash

    _before_the_lock(monkeypatch, change_password)

    response = client.post(
        "/auth/login", json={"email": test_user.email, "password": PASSWORD}
    )

    assert response.status_code == 401
    assert response.json()["detail"]["messageCode"] == "AUTH_INVALID_CREDENTIALS"
    assert "set-cookie" not in response.headers
    assert _tokens(test_db) == []


@pytest.mark.parametrize("start", ["login", "rotation"])
def test_access_token_keeps_the_version_seen_under_the_lock(
    test_db, test_user, monkeypatch, start
):
    """A reset right after the commit must still end the new access token."""
    user_id, hashed_password = test_user.id, test_user.hashed_password
    version = test_user.session_version
    raw = issue_refresh_token(test_db, user_id)
    _count_commits(monkeypatch, test_db, then=lambda: _bump_session_version(user_id))

    if start == "login":
        _, access_token = start_password_session(test_db, user_id, hashed_password)
    else:
        _, access_token = rotate_refresh_token(test_db, raw)

    assert verify_token(access_token)["session_version"] == version


def test_login_holds_the_user_lock_when_it_commits(client, locked_at_commit):
    response = client.post(
        "/auth/login", json={"email": "test@example.com", "password": PASSWORD}
    )

    assert response.status_code == 200
    assert locked_at_commit == [True]


def test_rotation_holds_the_user_lock_when_it_commits(
    client, test_db, test_user, locked_at_commit
):
    client.cookies.set("refresh_token", issue_refresh_token(test_db, test_user.id))
    locked_at_commit.clear()  # issuing the token above committed too

    response = client.post("/auth/refresh")

    assert response.status_code == 200
    assert locked_at_commit == [True]


def test_reset_locks_the_user_only_after_hashing(
    client, test_db, test_user, monkeypatch
):
    """The lock is taken as the user is loaded, and not held during bcrypt."""
    test_user.password_reset_token = hash_one_time_token("reset_link")
    test_user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
    test_db.commit()
    user_id = test_user.id
    seen: list[tuple[str, bool]] = []
    real_prove_email = auth_routes.prove_email

    def hash_and_probe(password):
        seen.append(("hashing", _row_is_locked(user_id)))
        return hash_password(password)

    # Before the real call, which takes the lock on its own account
    def probe_and_prove(db, user, *, keep_password):
        seen.append(("loaded", _row_is_locked(user_id)))
        return real_prove_email(db, user, keep_password=keep_password)

    monkeypatch.setattr(auth_routes, "hash_password", hash_and_probe)
    monkeypatch.setattr(auth_routes, "prove_email", probe_and_prove)

    response = client.post(
        "/auth/reset-password",
        json={"token": "reset_link", "new_password": "ownerpass123"},
    )

    assert response.status_code == 200
    assert seen == [("hashing", False), ("loaded", True)]


def test_first_proof_locks_the_user_before_removing_anything(
    test_db, unproven_user, monkeypatch
):
    seen: list[bool] = []
    real_revoke = account_proof.revoke_active_refresh_tokens

    def revoke(db, user_id):
        seen.append(_row_is_locked(user_id))
        real_revoke(db, user_id)

    monkeypatch.setattr(account_proof, "revoke_active_refresh_tokens", revoke)

    prove_email(test_db, unproven_user, keep_password=False)

    assert seen == [True]


def test_proof_sees_an_account_proven_since_it_was_loaded(test_db, unproven_user):
    """Else a second proof would remove what the first one's owner just set."""
    assert unproven_user.email_proven_at is None
    with TestingSessionLocal() as other:
        user = other.get(User, unproven_user.id)
        user.email_proven_at = datetime.now(UTC)
        user.hashed_password = hash_password(PASSWORD)
        other.commit()

    assert prove_email(test_db, unproven_user, keep_password=False) == []

    test_db.commit()
    assert unproven_user.hashed_password
    assert len(unproven_user.oauth_accounts) == 1


def test_proof_removes_an_identity_linked_since_the_list_was_loaded(
    test_db, unproven_user
):
    assert len(unproven_user.oauth_accounts) == 1
    with TestingSessionLocal() as other:
        other.add(
            OAuthAccount(
                user_id=unproven_user.id,
                provider=OAuthProvider.GOOGLE,
                subject="g-1",
                email=unproven_user.email,
            )
        )
        other.commit()

    removed = prove_email(test_db, unproven_user, keep_password=False)

    test_db.commit()
    assert removed == [OAuthProvider.GOOGLE, OAuthProvider.GITHUB]
    assert unproven_user.oauth_accounts == []


def _delete_account(client, user):
    token = auth_service.create_user_access_token(user)
    return client.request(
        "DELETE",
        "/users/me",
        json={"password": PASSWORD},
        headers={"Authorization": f"Bearer {token}"},
    )


def test_account_deletion_locks_the_user_before_deleting_anything(
    client, test_db, test_user, sample_todo
):
    """Rotation and reset lock the user first; any other order can deadlock."""
    user_id = test_user.id
    issue_refresh_token(test_db, user_id)
    test_db.refresh(test_user)
    seen: list[bool] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("DELETE"):
            seen.append(_row_is_locked(user_id))

    event.listen(test_engine, "before_cursor_execute", record)
    try:
        response = _delete_account(client, test_user)
    finally:
        event.remove(test_engine, "before_cursor_execute", record)

    assert response.status_code == 200
    # Refresh token, todo and user, each deleted with the lock already held
    assert seen == [True, True, True]


def test_account_deletion_verifies_the_password_before_locking(
    client, test_user, monkeypatch
):
    """bcrypt is slow: logins and refreshes must not wait for it."""
    user_id = test_user.id
    seen: list[bool] = []
    real_verify = users_routes.verify_password

    def probe_and_verify(password, hashed_password):
        seen.append(_row_is_locked(user_id))
        return real_verify(password, hashed_password)

    monkeypatch.setattr(users_routes, "verify_password", probe_and_verify)

    assert _delete_account(client, test_user).status_code == 200
    assert seen == [False]


@pytest.mark.parametrize(
    "new_hash", [hash_password("changed123"), None], ids=["reset", "first_proof"]
)
def test_account_is_kept_once_the_password_has_changed(
    client, test_db, test_user, monkeypatch, new_hash
):
    """Changed by a reset, or dropped by a first proof, after it was verified."""
    user_id = test_user.id
    real_lock_user = users_routes.lock_user

    def change_password_and_lock(db, locked_id):
        with TestingSessionLocal() as other:
            other.get(User, locked_id).hashed_password = new_hash
            other.commit()
        return real_lock_user(db, locked_id)

    monkeypatch.setattr(users_routes, "lock_user", change_password_and_lock)

    response = _delete_account(client, test_user)

    assert response.status_code == 403
    assert response.json()["detail"]["messageCode"] == "USER_INVALID_PASSWORD"
    assert not _row_is_locked(user_id)
    test_db.expire_all()
    assert test_db.get(User, user_id) is not None


def test_account_deletion_runs_off_the_event_loop():
    """It waits for a row lock and runs bcrypt; both block."""
    assert not inspect.iscoroutinefunction(users_routes.delete_account)
