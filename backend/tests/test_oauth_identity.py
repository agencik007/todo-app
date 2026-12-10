"""
Tests for who may sign in with a provider identity, and who may connect one.

A mistake here lets somebody into another person's account, so every rule has
its own test. Competing changes are made from a second session just before the
user row is locked, so nothing depends on timing.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from config.api_messages import ApiMessages
from config.oauth import OAuthProvider
from models.oauth_account import OAuthAccount
from models.push_subscription import PushSubscription
from models.user import User
from services import oauth_identity
from services.auth_service import hash_password, issue_refresh_token
from services.oauth_identity import (
    OAuthRejected,
    connect_provider,
    sign_in_with_provider,
)
from services.oauth_providers import ProviderProfile
from tests.conftest import TestingSessionLocal

GOOGLE = OAuthProvider.GOOGLE
GITHUB = OAuthProvider.GITHUB


def profile(
    provider=GOOGLE,
    subject="s1",
    email="jan@gmail.com",
    email_verified=True,
    authoritative=True,
) -> ProviderProfile:
    return ProviderProfile(
        provider=provider,
        subject=subject,
        email=email,
        email_verified=email_verified,
        authoritative=authoritative,
        avatar_url=None,
    )


def _account(db, email="jan@gmail.com", proven=True, **fields) -> User:
    values = {
        "hashed_password": hash_password("testpassword123"),
        "is_active": True,
        "is_verified": True,
        "email_proven_at": datetime.now(UTC) if proven else None,
    } | fields
    user = User(email=email, **values)
    db.add(user)
    db.commit()
    return user


def _link(db, user, provider=GOOGLE, subject="s1", email=None) -> None:
    db.add(
        OAuthAccount(
            user_id=user.id,
            provider=provider,
            subject=subject,
            email=email or user.email,
        )
    )
    db.commit()


def _identities(db) -> list[tuple[int, OAuthProvider, str]]:
    db.expire_all()
    return sorted(
        (a.user_id, a.provider, a.subject) for a in db.query(OAuthAccount).all()
    )


def _assert_rejected(db, code: ApiMessages, call) -> None:
    with pytest.raises(OAuthRejected) as rejected:
        call()
    assert rejected.value.code == code
    # Nothing is left open, so no user row stays locked
    assert not db.in_transaction()


def _before_the_lock(monkeypatch, competing_change) -> None:
    """Commit `competing_change(db)` just before the user row is locked."""
    real_lock_user = oauth_identity.lock_user

    def lock_user(db, user_id):
        with TestingSessionLocal() as other:
            competing_change(other)
            other.commit()
        return real_lock_user(db, user_id)

    monkeypatch.setattr(oauth_identity, "lock_user", lock_user)


def _deactivate(user_id: int):
    def change(db):
        db.get(User, user_id).is_active = False

    return change


# --- Signing in: a new account ---


def test_new_account(test_db):
    result = sign_in_with_provider(test_db, profile(), "pl")

    assert not test_db.in_transaction()  # committed
    assert result.created
    assert not result.linked
    assert result.removed_providers == []
    user = result.user
    assert user.email == "jan@gmail.com"
    assert not user.has_password
    assert user.is_active
    assert user.is_verified
    assert user.language == "pl"
    assert user.email_proven_at
    assert _identities(test_db) == [(user.id, GOOGLE, "s1")]
    assert user.oauth_accounts[0].email == "jan@gmail.com"


def test_new_account_from_non_authoritative_provider_is_unproven(test_db):
    result = sign_in_with_provider(
        test_db, profile(provider=GITHUB, authoritative=False), "en"
    )

    assert result.created
    assert result.user.is_verified
    assert result.user.email_proven_at is None


# --- Signing in: an identity that is already linked ---


def test_linked_identity_signs_in_when_the_provider_email_changed(test_db):
    user = _account(test_db)
    _link(test_db, user)

    result = sign_in_with_provider(test_db, profile(email="new@gmail.com"), "en")

    assert not test_db.in_transaction()
    assert result.user.id == user.id
    assert not result.created
    assert not result.linked
    assert result.removed_providers == []
    assert result.user.email == "jan@gmail.com"
    assert result.user.oauth_accounts[0].email == "new@gmail.com"
    assert test_db.query(User).count() == 1


def test_linked_identity_needs_no_email_from_the_provider(test_db):
    user = _account(test_db)
    _link(test_db, user, provider=GITHUB)

    result = sign_in_with_provider(
        test_db,
        profile(provider=GITHUB, email=None, email_verified=False, authoritative=False),
        "en",
    )

    assert result.user.id == user.id
    assert result.user.oauth_accounts[0].email == "jan@gmail.com"


def test_linked_identity_authoritative_for_the_account_only_proves_it(test_db):
    user = _account(test_db, proven=False)
    _link(test_db, user)
    _link(test_db, user, provider=GITHUB, subject="gh")
    issue_refresh_token(test_db, user.id)
    test_db.add(
        PushSubscription(
            user_id=user.id,
            endpoint="https://fcm.googleapis.com/fcm/send/1",
            p256dh="key",
            auth="secret",
        )
    )
    test_db.commit()
    session_version = user.session_version

    result = sign_in_with_provider(test_db, profile(email="JAN@gmail.com"), "en")

    assert result.removed_providers == []
    assert result.user.email_proven_at
    assert result.user.has_password
    assert result.user.session_version == session_version
    assert len(result.user.oauth_accounts) == 2
    assert len(result.user.push_subscriptions) == 1
    assert [t.revoked_at for t in result.user.refresh_tokens] == [None]


@pytest.mark.parametrize(
    "unproving",
    [
        # Runs a mailbox, but not the one the account is registered with
        profile(email="other@gmail.com"),
        profile(authoritative=False),
    ],
)
def test_linked_identity_that_cannot_prove_the_email(test_db, unproving):
    user = _account(test_db, proven=False)
    _link(test_db, user)

    result = sign_in_with_provider(test_db, unproving, "en")

    assert result.user.email_proven_at is None


def test_linked_identity_of_an_inactive_account_is_rejected(test_db):
    user = _account(test_db, proven=False, is_active=False)
    _link(test_db, user, email="old@gmail.com")

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_INACTIVE_USER,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert user.email_proven_at is None
    assert user.oauth_accounts[0].email == "old@gmail.com"


def test_identity_removed_while_waiting_for_the_lock_is_rejected(
    test_db, monkeypatch, unproven_user
):
    # A first proof takes a stranger's GitHub away during their sign-in
    _before_the_lock(monkeypatch, lambda db: db.query(OAuthAccount).delete())
    stranger = profile(
        provider=GITHUB,
        subject="12345",
        email=unproven_user.email,
        authoritative=False,
    )

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: sign_in_with_provider(test_db, stranger, "en"),
    )


def test_account_deactivated_while_a_linked_identity_signs_in(test_db, monkeypatch):
    user = _account(test_db)
    _link(test_db, user)
    _before_the_lock(monkeypatch, _deactivate(user.id))

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_INACTIVE_USER,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )


# --- Signing in: an identity that is not linked yet ---


@pytest.mark.parametrize(
    "unverified",
    [
        profile(email=None, email_verified=False, authoritative=False),
        profile(email_verified=False, authoritative=False),
    ],
)
@pytest.mark.parametrize("has_account", [False, True])
def test_sign_in_without_a_verified_email_is_rejected(test_db, unverified, has_account):
    if has_account:
        _account(test_db)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_EMAIL_NOT_VERIFIED,
        lambda: sign_in_with_provider(test_db, unverified, "en"),
    )

    assert test_db.query(User).count() == int(has_account)
    assert _identities(test_db) == []


def test_email_matches_ignoring_case(test_db):
    user = _account(test_db, email="Jan@Gmail.com")

    result = sign_in_with_provider(test_db, profile(email="jan@gmail.com"), "en")

    assert result.user.id == user.id
    assert test_db.query(User).count() == 1


def test_two_accounts_with_the_email_are_rejected(test_db):
    _account(test_db, email="jan@gmail.com")
    _account(test_db, email="Jan@gmail.com")

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_ACCOUNT_EXISTS,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert _identities(test_db) == []


@pytest.mark.parametrize("provider", [GOOGLE, GITHUB])
@pytest.mark.parametrize("fields", [{}, {"proven": False}, {"is_active": False}])
def test_non_authoritative_provider_cannot_open_an_account(test_db, provider, fields):
    user = _account(test_db, **fields)
    proven_at = user.email_proven_at

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_ACCOUNT_EXISTS,
        lambda: sign_in_with_provider(
            test_db, profile(provider=provider, authoritative=False), "en"
        ),
    )

    assert _identities(test_db) == []
    assert user.has_password
    assert user.email_proven_at == proven_at


def test_inactive_account_is_not_opened_by_email(test_db):
    user = _account(test_db, proven=False, is_active=False, is_verified=False)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_INACTIVE_USER,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert _identities(test_db) == []
    assert user.has_password
    assert not user.is_verified
    assert user.email_proven_at is None


def test_account_deactivated_while_being_opened_by_email(test_db, monkeypatch):
    user = _account(test_db)
    _before_the_lock(monkeypatch, _deactivate(user.id))

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_INACTIVE_USER,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert _identities(test_db) == []


def test_authoritative_provider_links_a_proven_account(test_db):
    user = _account(test_db)
    _link(test_db, user, provider=GITHUB, subject="gh")

    result = sign_in_with_provider(test_db, profile(), "pl")

    assert not test_db.in_transaction()
    assert result.user.id == user.id
    assert result.linked
    assert not result.created
    assert result.removed_providers == []
    assert result.user.has_password
    assert result.user.language == "en"  # the account keeps its own
    assert _identities(test_db) == [
        (user.id, GITHUB, "gh"),
        (user.id, GOOGLE, "s1"),
    ]


def test_authoritative_provider_takes_over_an_unverified_password_account(test_db):
    # Registered by anyone who typed this address: the owner gets it, they do not
    user = _account(test_db, proven=False, is_verified=False)

    result = sign_in_with_provider(test_db, profile(), "en")

    assert result.user.id == user.id
    assert result.linked
    assert not result.user.has_password
    assert result.user.is_verified
    assert result.user.email_proven_at
    assert _identities(test_db) == [(user.id, GOOGLE, "s1")]


def test_authoritative_provider_removes_a_strangers_github(test_db, unproven_user):
    result = sign_in_with_provider(test_db, profile(email=unproven_user.email), "en")

    assert result.linked
    assert result.removed_providers == [GITHUB]
    assert _identities(test_db) == [(unproven_user.id, GOOGLE, "s1")]


def test_proven_account_with_another_google_identity_is_rejected(test_db):
    user = _account(test_db)
    _link(test_db, user, subject="other")

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_ACCOUNT_EXISTS,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert _identities(test_db) == [(user.id, GOOGLE, "other")]


def test_unproven_account_has_its_other_google_identity_replaced(test_db):
    user = _account(test_db, proven=False, hashed_password=None)
    _link(test_db, user, subject="other")

    result = sign_in_with_provider(test_db, profile(), "en")

    assert result.removed_providers == [GOOGLE]
    assert _identities(test_db) == [(user.id, GOOGLE, "s1")]


# --- Signing in: failures underneath ---


def test_unique_violation_on_commit_is_rejected(test_db, monkeypatch):
    # As if the account appeared between the email lookup and the insert
    _account(test_db)
    monkeypatch.setattr(oauth_identity, "_accounts_with_email", lambda db, email: [])

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert test_db.query(User).count() == 1
    assert _identities(test_db) == []


def test_unique_violation_during_the_proof_is_rejected(test_db, monkeypatch):
    user = _account(test_db, proven=False)

    def fail(*args, **kwargs):
        raise IntegrityError("INSERT", {}, Exception("duplicate"))

    monkeypatch.setattr(oauth_identity, "prove_email", fail)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: sign_in_with_provider(test_db, profile(), "en"),
    )

    assert user.has_password
    assert _identities(test_db) == []


# --- Connecting from Settings ---


def test_connect_with_a_different_email_proves_nothing(test_db, unproven_user):
    connect_provider(test_db, unproven_user, profile())

    assert not test_db.in_transaction()
    assert unproven_user.email_proven_at is None
    assert _identities(test_db) == [
        (unproven_user.id, GITHUB, "12345"),
        (unproven_user.id, GOOGLE, "s1"),
    ]
    google = next(a for a in unproven_user.oauth_accounts if a.provider == GOOGLE)
    assert google.email == "jan@gmail.com"


def test_connect_authoritative_for_the_account_proves_it_and_removes_nothing(test_db):
    user = _account(test_db, email="Jan@Gmail.com", proven=False)
    _link(test_db, user, provider=GITHUB, subject="gh")
    session_version = user.session_version

    connect_provider(test_db, user, profile())

    assert user.email_proven_at
    assert user.has_password
    assert user.session_version == session_version
    assert _identities(test_db) == [
        (user.id, GITHUB, "gh"),
        (user.id, GOOGLE, "s1"),
    ]


def test_connect_non_authoritative_with_the_same_email_proves_nothing(test_db):
    user = _account(test_db, proven=False)

    connect_provider(test_db, user, profile(provider=GITHUB, authoritative=False))

    assert user.email_proven_at is None
    assert _identities(test_db) == [(user.id, GITHUB, "s1")]


@pytest.mark.parametrize(
    "unverified",
    [
        profile(email=None, email_verified=False, authoritative=False),
        profile(email_verified=False, authoritative=False),
    ],
)
def test_connect_without_a_verified_email_is_rejected(test_db, test_user, unverified):
    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_EMAIL_NOT_VERIFIED,
        lambda: connect_provider(test_db, test_user, unverified),
    )

    assert _identities(test_db) == []


def test_connect_identity_of_another_user_is_rejected(test_db, test_user, second_user):
    _link(test_db, second_user)

    _assert_rejected(
        test_db,
        ApiMessages.USER_IDENTITY_TAKEN,
        lambda: connect_provider(test_db, test_user, profile()),
    )

    assert _identities(test_db) == [(second_user.id, GOOGLE, "s1")]


@pytest.mark.parametrize("linked_subject", ["s1", "other"])
def test_connect_a_provider_twice_is_rejected(test_db, test_user, linked_subject):
    _link(test_db, test_user, subject=linked_subject)

    _assert_rejected(
        test_db,
        ApiMessages.USER_PROVIDER_ALREADY_CONNECTED,
        lambda: connect_provider(test_db, test_user, profile()),
    )

    assert _identities(test_db) == [(test_user.id, GOOGLE, linked_subject)]


def test_connect_to_an_inactive_account_is_rejected(test_db):
    # The callback carries no access token, so no dependency has checked this
    user = _account(test_db, proven=False, is_active=False)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_INACTIVE_USER,
        lambda: connect_provider(test_db, user, profile()),
    )

    assert user.email_proven_at is None
    assert _identities(test_db) == []


def test_connect_is_rejected_if_the_sessions_ended_meanwhile(
    test_db, monkeypatch, test_user
):
    # A password reset or first proof must not be followed by a new way in
    user_id = test_user.id

    def end_sessions(db):
        db.get(User, user_id).session_version += 1

    _before_the_lock(monkeypatch, end_sessions)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: connect_provider(test_db, test_user, profile()),
    )

    assert _identities(test_db) == []


def test_one_identity_cannot_belong_to_two_users(
    test_db, monkeypatch, test_user, second_user
):
    """The (provider, subject) constraint, behind the check that precedes it."""
    _link(test_db, second_user)
    monkeypatch.setattr(oauth_identity, "_find_identity", lambda db, profile: None)

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: connect_provider(test_db, test_user, profile()),
    )

    assert _identities(test_db) == [(second_user.id, GOOGLE, "s1")]


def test_one_user_cannot_have_two_identities_of_a_provider(
    test_db, monkeypatch, test_user
):
    """The (user_id, provider) constraint, behind the check that precedes it."""
    _link(test_db, test_user, subject="other")
    monkeypatch.setattr(
        oauth_identity, "_has_provider", lambda db, user_id, provider: False
    )

    _assert_rejected(
        test_db,
        ApiMessages.AUTH_OAUTH_FAILED,
        lambda: connect_provider(test_db, test_user, profile()),
    )

    assert _identities(test_db) == [(test_user.id, GOOGLE, "other")]
