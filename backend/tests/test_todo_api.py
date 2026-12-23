"""
Tests for Todo API endpoints.

These tests verify that our REST API works correctly:
- GET /todos - retrieve all todos
- GET /todos/{id} - retrieve single todo
- POST /todos - create new todo
- PUT /todos/{id} - update existing todo
- DELETE /todos/{id} - delete todo
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from config.api_messages import ApiMessages, api_error
from models.category import Category
from models.todo import Todo
from models.user import User
from tests.conftest import TestingSessionLocal


class TestTodoAPI:
    """Test the Todo REST API endpoints."""

    def test_get_empty_todos(self, authenticated_client: TestClient):
        """Test GET /todos returns empty list when no todos exist."""
        response = authenticated_client.get("/todos")

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0

    def test_create_todo(self, authenticated_client: TestClient):
        """Test POST /todos creates a new todo."""
        todo_data = {
            "title": "Test Todo",
            "description": "This is a test todo",
            "completed": False,
        }

        response = authenticated_client.post("/todos", json=todo_data)

        assert response.status_code == 201  # Created
        data = response.json()

        # Verify response contains all expected fields
        assert data["id"] is not None
        assert data["title"] == "Test Todo"
        assert data["description"] == "This is a test todo"
        assert not data["completed"]
        assert "createdAt" in data
        assert "updatedAt" in data
        assert "userId" in data  # Should have userId

    def test_create_todo_minimal(self, authenticated_client: TestClient):
        """Test POST /todos with minimal data (only title)."""
        todo_data = {"title": "Minimal Todo"}

        response = authenticated_client.post("/todos", json=todo_data)

        assert response.status_code == 201  # Created
        data = response.json()

        assert data["title"] == "Minimal Todo"
        assert data["description"] is None
        assert not data["completed"]

    def test_create_todo_validation_error(self, authenticated_client: TestClient):
        """Test POST /todos rejects invalid data."""
        # Missing title
        response = authenticated_client.post("/todos", json={"description": "No title"})
        assert response.status_code == 422  # Validation error

        # Empty title
        response = authenticated_client.post("/todos", json={"title": ""})
        assert response.status_code == 422

    def test_get_todos_returns_all_without_a_limit(
        self, authenticated_client: TestClient
    ):
        """The frontend sends no paging params, so nothing may be cut off."""
        titles = [f"Todo {number}" for number in range(101)]
        for index, title in enumerate(titles):
            authenticated_client.post("/todos", json={"title": title, "index": index})

        response = authenticated_client.get("/todos")

        assert response.status_code == 200
        assert [todo["title"] for todo in response.json()] == titles

        limited = authenticated_client.get("/todos", params={"limit": 2})
        assert len(limited.json()) == 2

    def test_get_todos_after_create(self, authenticated_client: TestClient):
        """Test GET /todos returns created todos."""
        # Create a todo first
        todo_data = {"title": "List Test Todo"}
        authenticated_client.post("/todos", json=todo_data)

        # Get all todos
        response = authenticated_client.get("/todos")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["title"] == "List Test Todo"

    def test_get_single_todo(self, authenticated_client: TestClient):
        """Test GET /todos/{id} returns specific todo."""
        # Create a todo first
        todo_data = {"title": "Single Todo"}
        create_response = authenticated_client.post("/todos", json=todo_data)
        todo_id = create_response.json()["id"]

        # Get the specific todo
        response = authenticated_client.get(f"/todos/{todo_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == todo_id
        assert data["title"] == "Single Todo"

    def test_get_nonexistent_todo(self, authenticated_client: TestClient):
        """Test GET /todos/{id} returns 404 for non-existent todo."""
        response = authenticated_client.get("/todos/999")

        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["messageCode"] == "TODO_NOT_FOUND"

    def test_get_other_users_todo_forbidden(
        self, authenticated_client: TestClient, test_db, second_user
    ):
        """Test GET /todos/{id} rejects access to another user's todo."""
        foreign_todo = Todo(title="Foreign Todo", user_id=second_user.id)
        test_db.add(foreign_todo)
        test_db.commit()
        test_db.refresh(foreign_todo)

        response = authenticated_client.get(f"/todos/{foreign_todo.id}")

        # Returns 404, not 403 - same as a non-existent todo, so the
        # response can't be used to enumerate other users' todo IDs.
        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["messageCode"] == "TODO_NOT_FOUND"

    def test_update_todo(self, authenticated_client: TestClient):
        """Test PUT /todos/{id} updates existing todo."""
        # Create a todo first
        todo_data = {"title": "Original Title", "completed": False}
        create_response = authenticated_client.post("/todos", json=todo_data)
        todo_id = create_response.json()["id"]

        # Update the todo
        update_data = {
            "title": "Updated Title",
            "description": "Updated description",
            "completed": True,
        }
        response = authenticated_client.put(f"/todos/{todo_id}", json=update_data)

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == todo_id
        assert data["title"] == "Updated Title"
        assert data["description"] == "Updated description"
        assert data["completed"]

    def test_partial_update_todo(self, authenticated_client: TestClient):
        """Test PUT /todos/{id} allows partial updates."""
        # Create a todo first
        todo_data = {
            "title": "Original",
            "description": "Original desc",
            "completed": False,
        }
        create_response = authenticated_client.post("/todos", json=todo_data)
        todo_id = create_response.json()["id"]

        # Update only the title
        update_data = {"title": "Only Title Changed"}
        response = authenticated_client.put(f"/todos/{todo_id}", json=update_data)

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Only Title Changed"
        assert data["description"] == "Original desc"  # Should remain unchanged
        assert not data["completed"]  # Should remain unchanged

    def test_update_nonexistent_todo(self, authenticated_client: TestClient):
        """Test PUT /todos/{id} returns 404 for non-existent todo."""
        update_data = {"title": "Updated Title"}
        response = authenticated_client.put("/todos/999", json=update_data)

        assert response.status_code == 404

    def test_delete_todo(self, authenticated_client: TestClient):
        """Test DELETE /todos/{id} deletes existing todo."""
        # Create a todo first
        todo_data = {"title": "Todo to Delete"}
        create_response = authenticated_client.post("/todos", json=todo_data)
        todo_id = create_response.json()["id"]

        # Delete the todo
        response = authenticated_client.delete(f"/todos/{todo_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "TODO_DELETED_SUCCESS"

        # Verify it's gone
        get_response = authenticated_client.get(f"/todos/{todo_id}")
        assert get_response.status_code == 404

        # Verify it's not in the list
        list_response = authenticated_client.get("/todos")
        data = list_response.json()
        assert len(data) == 0

    def test_delete_nonexistent_todo(self, authenticated_client: TestClient):
        """Test DELETE /todos/{id} returns 404 for non-existent todo."""
        response = authenticated_client.delete("/todos/999")

        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["messageCode"] == "TODO_NOT_FOUND"

    def test_health_endpoint(self, client: TestClient):
        """Test GET /health endpoint."""
        response = client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_root_endpoint(self, client: TestClient):
        """Test GET / root endpoint."""
        response = client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "Todo API" in data["message"]

    def test_pagination_skip_limit(self, authenticated_client: TestClient):
        """Test GET /todos with skip and limit parameters."""
        # Create multiple todos
        for i in range(5):
            authenticated_client.post("/todos", json={"title": f"Todo {i}"})

        # Get first 2 todos
        response = authenticated_client.get("/todos?skip=0&limit=2")
        data = response.json()
        assert len(data) == 2

        # Get next 2 todos
        response = authenticated_client.get("/todos?skip=2&limit=2")
        data = response.json()
        assert len(data) == 2

        # Skip beyond available data
        response = authenticated_client.get("/todos?skip=10&limit=2")
        data = response.json()
        assert len(data) == 0

    def test_get_todos_requires_auth(self, client: TestClient):
        """Test GET /todos requires authentication."""
        response = client.get("/todos")
        assert response.status_code == 401

    def test_create_todo_requires_auth(self, client: TestClient):
        """Test POST /todos requires authentication."""
        todo_data = {"title": "Test Todo"}
        response = client.post("/todos", json=todo_data)
        assert response.status_code == 401

    def test_create_todo_rejects_foreign_category(
        self, authenticated_client: TestClient, test_db, second_user
    ):
        """Test POST /todos rejects assigning todo to a category from another user."""
        foreign_category = Category(
            name="Foreign", color="blue", user_id=second_user.id
        )
        test_db.add(foreign_category)
        test_db.commit()
        test_db.refresh(foreign_category)

        response = authenticated_client.post(
            "/todos", json={"title": "Todo", "categoryId": foreign_category.id}
        )

        # Returns 404, not 403 - same as a non-existent category, so the
        # response can't be used to enumerate other users' category IDs.
        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    def test_create_todo_with_client_id(self, authenticated_client: TestClient):
        """Test POST /todos stores and returns the client_id."""
        client_id = "0b6c3a52-9c1e-4c2b-8a39-5d3f1f2a7e10"

        response = authenticated_client.post(
            "/todos", json={"title": "Offline todo", "clientId": client_id}
        )

        assert response.status_code == 201
        assert response.json()["clientId"] == client_id

    def test_create_todo_repeated_client_id_returns_existing(
        self, authenticated_client: TestClient, test_db
    ):
        """Test a retried create with the same client_id doesn't duplicate."""
        client_id = "0b6c3a52-9c1e-4c2b-8a39-5d3f1f2a7e10"
        first = authenticated_client.post(
            "/todos", json={"title": "Offline todo", "clientId": client_id}
        )

        retry = authenticated_client.post(
            "/todos", json={"title": "Offline todo", "clientId": client_id}
        )

        assert retry.status_code == 200
        assert retry.json()["id"] == first.json()["id"]
        assert retry.json()["ownerEmail"] == first.json()["ownerEmail"]
        assert test_db.query(Todo).count() == 1

    def test_create_todo_concurrent_client_id_returns_existing(
        self, authenticated_client: TestClient, test_db, test_user, monkeypatch
    ):
        """Test the unique constraint catches a create that raced past the lookup."""
        import routes.todo

        client_id = "0b6c3a52-9c1e-4c2b-8a39-5d3f1f2a7e10"
        winner = Todo(title="Winner", user_id=test_user.id, client_id=client_id)
        test_db.add(winner)
        test_db.commit()
        test_db.refresh(winner)

        # The first lookup misses, as if the other request committed just after it.
        real_lookup = routes.todo.find_todo_by_client_id
        lookups = iter([lambda *args: None, real_lookup])
        monkeypatch.setattr(
            routes.todo,
            "find_todo_by_client_id",
            lambda *args: next(lookups)(*args),
        )

        response = authenticated_client.post(
            "/todos", json={"title": "Loser", "clientId": client_id}
        )

        assert response.status_code == 200
        assert response.json()["id"] == winner.id
        assert test_db.query(Todo).count() == 1

    def test_create_todo_client_id_is_scoped_per_user(
        self, authenticated_client: TestClient, test_db, second_user
    ):
        """Test another user's todo with the same client_id is not returned."""
        client_id = "0b6c3a52-9c1e-4c2b-8a39-5d3f1f2a7e10"
        test_db.add(Todo(title="Foreign", user_id=second_user.id, client_id=client_id))
        test_db.commit()

        response = authenticated_client.post(
            "/todos", json={"title": "Mine", "clientId": client_id}
        )

        assert response.status_code == 201
        assert response.json()["title"] == "Mine"
        assert test_db.query(Todo).count() == 2

    def test_create_todo_rejects_invalid_client_id(
        self, authenticated_client: TestClient
    ):
        """Test POST /todos rejects a client_id that is not a UUID."""
        response = authenticated_client.post(
            "/todos", json={"title": "Todo", "clientId": "not-a-uuid"}
        )

        assert response.status_code == 422

    def test_update_todo_category_id(self, authenticated_client: TestClient):
        """Test PUT /todos/{id} updates category assignment when category belongs to user."""
        first_category = authenticated_client.post(
            "/categories", json={"name": "First", "color": "blue"}
        ).json()
        second_category = authenticated_client.post(
            "/categories", json={"name": "Second", "color": "green"}
        ).json()

        created_todo = authenticated_client.post(
            "/todos", json={"title": "Grouped", "categoryId": first_category["id"]}
        ).json()

        response = authenticated_client.put(
            f"/todos/{created_todo['id']}", json={"categoryId": second_category["id"]}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["categoryId"] == second_category["id"]


class TestTodoDueDate:
    """Test the optional due date and time of a todo."""

    def test_create_with_date_and_time(self, authenticated_client: TestClient):
        """Test POST /todos stores a due date and time."""
        response = authenticated_client.post(
            "/todos", json={"title": "A", "dueDate": "2026-11-07", "dueTime": "14:00"}
        )

        assert response.status_code == 201
        data = response.json()
        assert data["dueDate"] == "2026-11-07"
        assert data["dueTime"] == "14:00:00"

    def test_create_with_date_only(self, authenticated_client: TestClient):
        """Test POST /todos accepts a due date without a time."""
        response = authenticated_client.post(
            "/todos", json={"title": "A", "dueDate": "2026-11-07"}
        )

        assert response.status_code == 201
        data = response.json()
        assert data["dueDate"] == "2026-11-07"
        assert data["dueTime"] is None

    def test_create_without_due_fields(self, authenticated_client: TestClient):
        """Test POST /todos leaves the due fields empty by default."""
        response = authenticated_client.post("/todos", json={"title": "A"})

        assert response.status_code == 201
        data = response.json()
        assert data["dueDate"] is None
        assert data["dueTime"] is None

    def test_create_time_without_date_is_rejected(
        self, authenticated_client: TestClient
    ):
        """Test POST /todos rejects a due time without a due date."""
        response = authenticated_client.post(
            "/todos", json={"title": "A", "dueTime": "14:00"}
        )

        assert response.status_code == 422
        assert response.json()["detail"] == api_error(
            ApiMessages.TODO_DUE_TIME_WITHOUT_DATE
        )

    def test_due_time_seconds_are_dropped(self, authenticated_client: TestClient):
        """Test the due time is stored with minute precision."""
        response = authenticated_client.post(
            "/todos",
            json={"title": "A", "dueDate": "2026-11-07", "dueTime": "14:00:59.5"},
        )

        assert response.status_code == 201
        assert response.json()["dueTime"] == "14:00:00"

    def test_due_time_with_offset_is_rejected(self, authenticated_client: TestClient):
        """Test a due time carrying a UTC offset is refused."""
        response = authenticated_client.post(
            "/todos",
            json={"title": "A", "dueDate": "2026-11-07", "dueTime": "14:00+02:00"},
        )

        assert response.status_code == 422

    def test_get_returns_due_fields(self, authenticated_client: TestClient):
        """Test GET /todos returns the stored due date and time."""
        authenticated_client.post(
            "/todos", json={"title": "A", "dueDate": "2026-11-07", "dueTime": "14:00"}
        )

        item = authenticated_client.get("/todos").json()[0]

        assert item["dueDate"] == "2026-11-07"
        assert item["dueTime"] == "14:00:00"

    def _create_dated(self, client: TestClient) -> int:
        """Create a todo due 2026-11-07 at 14:00 and return its id."""
        response = client.post(
            "/todos", json={"title": "A", "dueDate": "2026-11-07", "dueTime": "14:00"}
        )
        return response.json()["id"]

    def test_update_sets_due_fields(self, authenticated_client: TestClient):
        """Test PUT /todos/{id} changes the due date and time."""
        todo_id = self._create_dated(authenticated_client)

        response = authenticated_client.put(
            f"/todos/{todo_id}", json={"dueDate": "2026-11-08", "dueTime": "09:00"}
        )

        assert response.status_code == 200
        assert response.json()["dueDate"] == "2026-11-08"
        assert response.json()["dueTime"] == "09:00:00"

    def test_update_without_due_fields_keeps_them(
        self, authenticated_client: TestClient
    ):
        """Test PUT /todos/{id} without due fields leaves them untouched."""
        todo_id = self._create_dated(authenticated_client)

        response = authenticated_client.put(
            f"/todos/{todo_id}", json={"title": "Renamed"}
        )

        assert response.status_code == 200
        assert response.json()["dueDate"] == "2026-11-07"
        assert response.json()["dueTime"] == "14:00:00"

    def test_update_clearing_date_clears_time(self, authenticated_client: TestClient):
        """Test clearing the due date also clears the due time."""
        todo_id = self._create_dated(authenticated_client)

        response = authenticated_client.put(f"/todos/{todo_id}", json={"dueDate": None})

        assert response.status_code == 200
        assert response.json()["dueDate"] is None
        assert response.json()["dueTime"] is None

    def test_update_clearing_time_keeps_date(self, authenticated_client: TestClient):
        """Test clearing only the due time keeps the due date."""
        todo_id = self._create_dated(authenticated_client)

        response = authenticated_client.put(f"/todos/{todo_id}", json={"dueTime": None})

        assert response.status_code == 200
        assert response.json()["dueDate"] == "2026-11-07"
        assert response.json()["dueTime"] is None

    def test_update_time_on_undated_todo_is_rejected(
        self, authenticated_client: TestClient
    ):
        """Test a due time cannot be set on a todo without a date."""
        todo_id = authenticated_client.post("/todos", json={"title": "A"}).json()["id"]

        response = authenticated_client.put(
            f"/todos/{todo_id}", json={"title": "B", "dueTime": "10:00"}
        )

        assert response.status_code == 422
        assert response.json()["detail"] == api_error(
            ApiMessages.TODO_DUE_TIME_WITHOUT_DATE
        )
        item = authenticated_client.get("/todos").json()[0]
        assert item["title"] == "A"
        assert item["dueTime"] is None

    def test_update_date_null_and_time_set_is_rejected(
        self, authenticated_client: TestClient
    ):
        """Test clearing the date while setting a time is refused."""
        todo_id = self._create_dated(authenticated_client)

        response = authenticated_client.put(
            f"/todos/{todo_id}", json={"dueDate": None, "dueTime": "10:00"}
        )

        assert response.status_code == 422


CLICK = "2026-01-02T13:00:00Z"
LATER = "2026-01-03T09:00:00Z"


def parse_time(value: str) -> datetime:
    """Read a timestamp from a response (or a constant) as a datetime."""
    return datetime.fromisoformat(value)


class TestTodoCompletion:
    """Test the completion time of a todo (completedAt)."""

    def _create(self, client: TestClient) -> int:
        return client.post("/todos", json={"title": "A"}).json()["id"]

    def _update(self, client: TestClient, todo_id: int, body: dict) -> str | None:
        response = client.put(f"/todos/{todo_id}", json=body)
        assert response.status_code == 200
        return response.json()["completedAt"]

    def _complete_at_click(self, client: TestClient) -> int:
        todo_id = self._create(client)
        self._update(client, todo_id, {"completed": True, "completedAt": CLICK})
        return todo_id

    def test_completing_stores_the_click_time(self, authenticated_client: TestClient):
        """Test PUT keeps the time the client sends with the completion."""
        todo_id = self._create(authenticated_client)

        stored = self._update(
            authenticated_client, todo_id, {"completed": True, "completedAt": CLICK}
        )

        assert parse_time(stored) == parse_time(CLICK)

    def test_completing_without_time_uses_server_time(
        self, authenticated_client: TestClient
    ):
        """Test a completion without a time (previous frontend) is stamped."""
        todo_id = self._create(authenticated_client)

        before = datetime.now(UTC)
        stored = self._update(authenticated_client, todo_id, {"completed": True})
        after = datetime.now(UTC)

        assert before <= parse_time(stored) <= after

    def test_future_time_is_replaced_with_server_time(
        self, authenticated_client: TestClient
    ):
        """Test a wrong device clock never gets the change rejected."""
        todo_id = self._create(authenticated_client)
        tomorrow = (datetime.now(UTC) + timedelta(days=1)).isoformat()

        before = datetime.now(UTC)
        stored = self._update(
            authenticated_client, todo_id, {"completed": True, "completedAt": tomorrow}
        )
        after = datetime.now(UTC)

        assert before <= parse_time(stored) <= after

    @pytest.mark.parametrize(
        "implausible",
        ["0001-01-01T00:00:00+05:00", "1970-01-01T00:00:00Z"],
        ids=["year-1-with-offset", "reset-device-clock"],
    )
    def test_implausibly_old_time_is_replaced_with_server_time(
        self, authenticated_client: TestClient, implausible: str
    ):
        """Test a time before 2000 is stamped with the server time, not rejected."""
        todo_id = self._create(authenticated_client)

        before = datetime.now(UTC)
        stored = self._update(
            authenticated_client,
            todo_id,
            {"completed": True, "completedAt": implausible},
        )
        after = datetime.now(UTC)
        listed = authenticated_client.get("/todos")

        assert before <= parse_time(stored) <= after
        assert listed.status_code == 200
        assert listed.json()[0]["completedAt"] == stored

    def test_repeated_completion_without_time_keeps_it(
        self, authenticated_client: TestClient
    ):
        """Test later updates without a time leave the completion time alone."""
        todo_id = self._complete_at_click(authenticated_client)

        repeated = self._update(authenticated_client, todo_id, {"completed": True})
        renamed = self._update(authenticated_client, todo_id, {"title": "B"})

        assert parse_time(repeated) == parse_time(CLICK)
        assert parse_time(renamed) == parse_time(CLICK)

    def test_completion_from_before_recording_is_not_backfilled(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        """Test a todo completed without a recorded time never gets one guessed."""
        todo = Todo(
            title="Old", completed=True, completed_at=None, user_id=test_user.id
        )
        test_db.add(todo)
        test_db.commit()

        stored = self._update(authenticated_client, todo.id, {"completed": True})

        assert stored is None

    def test_redone_completion_takes_the_new_time(
        self, authenticated_client: TestClient
    ):
        """Test undo and redo merged into one change moves the time."""
        todo_id = self._complete_at_click(authenticated_client)

        stored = self._update(
            authenticated_client, todo_id, {"completed": True, "completedAt": LATER}
        )

        assert parse_time(stored) == parse_time(LATER)

    def test_undoing_clears_the_time(self, authenticated_client: TestClient):
        """Test an uncompleted todo has no completion time."""
        todo_id = self._complete_at_click(authenticated_client)

        stored = self._update(
            authenticated_client, todo_id, {"completed": False, "completedAt": CLICK}
        )

        assert stored is None

    def test_time_without_completed_is_ignored(self, authenticated_client: TestClient):
        """Test a completion time alone changes nothing."""
        todo_id = self._create(authenticated_client)

        stored = self._update(authenticated_client, todo_id, {"completedAt": CLICK})

        assert stored is None

    def test_create_completed(self, authenticated_client: TestClient):
        """Test POST /todos follows the same rules."""
        done = authenticated_client.post(
            "/todos", json={"title": "A", "completed": True, "completedAt": CLICK}
        )
        open_todo = authenticated_client.post(
            "/todos", json={"title": "B", "completed": False, "completedAt": CLICK}
        )

        assert done.status_code == 201
        assert parse_time(done.json()["completedAt"]) == parse_time(CLICK)
        assert open_todo.status_code == 201
        assert open_todo.json()["completedAt"] is None


def test_invalid_updates_leave_list_readable(authenticated_client):
    client = authenticated_client
    original = client.post("/todos", json={"title": "Valid"}).json()
    for change in (
        {"title": ""},
        {"title": None},
        {"completed": None},
        {"index": None},
    ):
        assert client.put(f"/todos/{original['id']}", json=change).status_code == 422
        assert client.get("/todos").json() == [original]


def test_negative_pagination_returns_validation_error(authenticated_client):
    for field in ("skip", "limit"):
        assert authenticated_client.get("/todos", params={field: -1}).status_code == 422


def test_schedule_uses_latest_timezone_after_authentication(
    authenticated_client, test_user
):
    def change_zone(zone):
        with TestingSessionLocal() as other:
            other.get(User, test_user.id).timezone = zone
            other.commit()

    change_zone("Europe/Warsaw")
    todo = authenticated_client.post(
        "/todos",
        json={"title": "Trip", "dueDate": "2030-07-01", "reminderOffsetMinutes": 0},
    ).json()
    assert todo["remindAt"] == "2030-07-01T07:00:00Z"
    change_zone("UTC")
    updated = authenticated_client.put(
        f"/todos/{todo['id']}", json={"dueDate": "2030-07-02"}
    )
    assert updated.json()["remindAt"] == "2030-07-02T09:00:00Z"
