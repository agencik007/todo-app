"""
Tests for API tokens: managing them, the routes that accept them, and their
end together with the user's sessions.
"""

from datetime import UTC, datetime, timedelta

import pytest
from starlette.requests import Request

from models.api_token import ApiToken
from models.todo import Todo
from routes.todo import suggestion_rate_limit_key
from services.account_proof import prove_email
from services.api_tokens import (
    API_TOKEN_PREFIX,
    MAX_API_TOKENS_PER_USER,
    ApiTokenRejected,
    create_api_token,
)
from services.auth_service import end_issued_access_tokens, hash_one_time_token

PASSWORD = "testpassword123"
READ = "todos:read"
WRITE = "todos:write"


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def session(client, test_user) -> dict[str, str]:
    """Headers of a signed-in session of test_user."""
    response = client.post(
        "/auth/login", json={"email": test_user.email, "password": PASSWORD}
    )
    assert response.status_code == 200
    return _bearer(response.json()["accessToken"])


def _create(client, session, scopes=(READ, WRITE), **body) -> dict:
    response = client.post(
        "/users/me/api-tokens",
        json={"name": "Claude", "scopes": list(scopes), **body},
        headers=session,
    )
    assert response.status_code == 201, response.json()
    return response.json()


@pytest.fixture
def api_token(client, session) -> str:
    """A token of test_user that may read and write todos."""
    return _create(client, session)["token"]


# =============================================================================
# Managing tokens
# =============================================================================


def test_create_returns_the_token_once(client, session, test_db):
    created = _create(client, session, expiresInDays=30)

    assert created["token"].startswith(API_TOKEN_PREFIX)
    assert created["token"].startswith(created["tokenPrefix"])
    assert created["name"] == "Claude"
    assert created["scopes"] == [READ, WRITE]
    assert created["lastUsedAt"] is None
    assert created["message"] == "API_TOKEN_CREATED_SUCCESS"
    expires_at = datetime.fromisoformat(created["expiresAt"])
    assert (
        timedelta(days=29, hours=23)
        < expires_at - datetime.now(UTC)
        <= timedelta(days=30)
    )

    stored = test_db.query(ApiToken).one()
    assert stored.token_hash == hash_one_time_token(created["token"])
    assert created["token"] not in (stored.token_hash, stored.token_prefix)

    listed = client.get("/users/me/api-tokens", headers=session).json()
    assert len(listed) == 1
    assert "token" not in listed[0]
    assert listed[0]["id"] == created["id"]


def test_token_without_lifetime_never_expires(client, session):
    assert _create(client, session)["expiresAt"] is None


def test_list_is_newest_first_and_only_mine(client, session, test_db, second_user):
    first = _create(client, session, scopes=[READ])
    second = _create(client, session, scopes=[WRITE])
    create_api_token(test_db, second_user.id, 0, "Other", [READ], None)

    listed = client.get("/users/me/api-tokens", headers=session).json()

    assert [token["id"] for token in listed] == [second["id"], first["id"]]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "scopes": [READ]},
        {"name": "   ", "scopes": [READ]},
        {"name": "x" * 51, "scopes": [READ]},
        {"name": "Claude", "scopes": []},
        {"name": "Claude", "scopes": ["account:delete"]},
        {"name": "Claude", "scopes": [READ], "expiresInDays": 0},
        {"name": "Claude", "scopes": [READ], "expiresInDays": 366},
    ],
)
def test_create_validates_the_body(client, session, body):
    response = client.post("/users/me/api-tokens", json=body, headers=session)
    assert response.status_code == 422


def test_create_trims_the_name_and_drops_repeated_scopes(client, session):
    created = _create(client, session, scopes=[WRITE, READ, WRITE])
    assert created["scopes"] == [WRITE, READ]

    created = client.post(
        "/users/me/api-tokens",
        json={"name": "  Claude Desktop  ", "scopes": [READ]},
        headers=session,
    ).json()
    assert created["name"] == "Claude Desktop"


def test_token_limit(client, session, test_db, test_user):
    for _ in range(MAX_API_TOKENS_PER_USER):
        create_api_token(test_db, test_user.id, 0, "Script", [READ], None)

    response = client.post(
        "/users/me/api-tokens",
        json={"name": "One more", "scopes": [READ]},
        headers=session,
    )

    assert response.status_code == 400
    assert response.json()["detail"]["messageCode"] == "API_TOKEN_LIMIT_REACHED"


def test_dead_tokens_do_not_count_and_are_deleted(client, session, test_db, test_user):
    for _ in range(MAX_API_TOKENS_PER_USER):
        create_api_token(test_db, test_user.id, 0, "Script", [READ], None)
    test_db.query(ApiToken).update({ApiToken.expires_at: datetime.now(UTC)})
    test_db.commit()

    _create(client, session)

    assert test_db.query(ApiToken).count() == 1


def test_revoke(client, session, api_token, test_db):
    token_id = test_db.query(ApiToken).one().id
    assert client.get("/todos", headers=_bearer(api_token)).status_code == 200

    response = client.delete(f"/users/me/api-tokens/{token_id}", headers=session)

    assert response.status_code == 200
    assert response.json()["message"] == "API_TOKEN_DELETED_SUCCESS"
    assert client.get("/todos", headers=_bearer(api_token)).status_code == 401
    assert client.get("/users/me/api-tokens", headers=session).json() == []


def test_revoke_unknown_or_someone_elses_token(client, session, test_db, second_user):
    other, _ = create_api_token(test_db, second_user.id, 0, "Other", [READ], None)

    for token_id in (other.id, other.id + 1000):
        response = client.delete(f"/users/me/api-tokens/{token_id}", headers=session)
        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "API_TOKEN_NOT_FOUND"
    assert test_db.query(ApiToken).count() == 1


def test_create_refused_when_sessions_ended_meanwhile(test_db, test_user):
    seen = test_user.session_version
    end_issued_access_tokens(test_user)
    test_db.commit()

    with pytest.raises(ApiTokenRejected) as rejected:
        create_api_token(test_db, test_user.id, seen, "Claude", [READ], None)

    assert rejected.value.code.value == "API_TOKEN_SESSION_ENDED"
    assert test_db.query(ApiToken).count() == 0


# =============================================================================
# Where a token is accepted
# =============================================================================


def test_token_manages_the_owners_todos(client, api_token, test_db, test_user):
    headers = _bearer(api_token)

    created = client.post(
        "/todos",
        json={"title": "Buy milk", "dueDate": "2027-01-10"},
        headers=headers,
    )
    assert created.status_code == 201
    todo_id = created.json()["id"]
    assert test_db.get(Todo, todo_id).user_id == test_user.id

    assert client.get("/todos", headers=headers).json()[0]["id"] == todo_id
    assert client.get(f"/todos/{todo_id}", headers=headers).status_code == 200
    updated = client.put(f"/todos/{todo_id}", json={"completed": True}, headers=headers)
    assert updated.json()["completed"] is True
    assert client.delete(f"/todos/{todo_id}", headers=headers).status_code == 200


def test_token_reads_categories(client, api_token, sample_category):
    headers = _bearer(api_token)

    listed = client.get("/categories", headers=headers)
    one = client.get(f"/categories/{sample_category.id}", headers=headers)

    assert [category["id"] for category in listed.json()] == [sample_category.id]
    assert one.status_code == 200


def test_token_cannot_reach_someone_elses_todo(client, api_token, test_db, second_user):
    todo = Todo(title="Not yours", user_id=second_user.id)
    test_db.add(todo)
    test_db.commit()

    response = client.get(f"/todos/{todo.id}", headers=_bearer(api_token))

    assert response.status_code == 404


@pytest.mark.parametrize(
    ("scopes", "method", "path", "body"),
    [
        ([READ], "post", "/todos", {"title": "Nope"}),
        ([READ], "delete", "/todos/1", None),
        ([WRITE], "get", "/todos", None),
        ([WRITE], "get", "/categories", None),
    ],
)
def test_token_needs_the_scope(client, session, scopes, method, path, body):
    token = _create(client, session, scopes=scopes)["token"]

    response = client.request(method, path, json=body, headers=_bearer(token))

    assert response.status_code == 403
    assert response.json()["detail"]["messageCode"] == "API_TOKEN_SCOPE_MISSING"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/auth/me"),
        ("get", "/users/me/api-tokens"),
        ("post", "/users/me/api-tokens"),
        ("get", "/users/me/connections"),
        ("delete", "/users/me"),
        ("post", "/categories"),
        ("get", "/categories/catalog"),
    ],
)
def test_token_is_refused_outside_its_routes(client, api_token, method, path):
    body = {"name": "x", "scopes": [READ], "password": PASSWORD, "color": "blue"}

    response = client.request(method, path, json=body, headers=_bearer(api_token))

    assert response.status_code == 401


def test_unknown_or_expired_token_is_refused(client, api_token, test_db):
    assert client.get("/todos", headers=_bearer("tda_unknown")).status_code == 401

    test_db.query(ApiToken).update(
        {ApiToken.expires_at: datetime.now(UTC) - timedelta(seconds=1)}
    )
    test_db.commit()

    assert client.get("/todos", headers=_bearer(api_token)).status_code == 401


def test_token_of_inactive_or_unverified_user(client, api_token, test_db, test_user):
    test_user.is_verified = False
    test_db.commit()
    assert client.get("/todos", headers=_bearer(api_token)).status_code == 403

    test_user.is_active = False
    test_db.commit()
    assert client.get("/todos", headers=_bearer(api_token)).status_code == 403


def test_use_is_recorded_at_most_once_a_minute(client, api_token, test_db):
    client.get("/todos", headers=_bearer(api_token))
    first_use = test_db.query(ApiToken).one().last_used_at
    assert first_use is not None

    client.get("/todos", headers=_bearer(api_token))
    test_db.expire_all()
    assert test_db.query(ApiToken).one().last_used_at == first_use

    test_db.query(ApiToken).update(
        {ApiToken.last_used_at: first_use - timedelta(minutes=2)}
    )
    test_db.commit()
    client.get("/todos", headers=_bearer(api_token))
    test_db.expire_all()
    assert test_db.query(ApiToken).one().last_used_at > first_use


def test_rate_limit_counts_per_api_token(api_token):
    request = Request(
        {
            "type": "http",
            "headers": [(b"authorization", f"Bearer {api_token}".encode())],
            "client": ("1.2.3.4", 1234),
        }
    )

    assert (
        suggestion_rate_limit_key(request)
        == f"api-token:{hash_one_time_token(api_token)}"
    )


# =============================================================================
# Tokens end with the user's sessions
# =============================================================================


def test_password_reset_ends_tokens(client, api_token, session, test_db, test_user):
    test_user.password_reset_token = hash_one_time_token("reset_link")
    test_user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
    test_db.commit()
    response = client.post(
        "/auth/reset-password",
        json={"token": "reset_link", "new_password": "ownerpass123"},
    )
    assert response.status_code == 200

    assert client.get("/todos", headers=_bearer(api_token)).status_code == 401
    login = client.post(
        "/auth/login", json={"email": test_user.email, "password": "ownerpass123"}
    )
    new_session = _bearer(login.json()["accessToken"])
    assert client.get("/users/me/api-tokens", headers=new_session).json() == []

    new_token = _create(client, new_session)["token"]
    assert client.get("/todos", headers=_bearer(new_token)).status_code == 200


def test_first_proof_ends_tokens(client, test_db, unproven_user):
    _, raw_token = create_api_token(
        test_db, unproven_user.id, 0, "Claude", [READ], None
    )
    assert client.get("/todos", headers=_bearer(raw_token)).status_code == 200

    prove_email(test_db, unproven_user, keep_password=False)
    test_db.commit()

    assert client.get("/todos", headers=_bearer(raw_token)).status_code == 401
