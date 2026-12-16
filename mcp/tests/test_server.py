"""
Tests for the MCP tools against a fake todo app API (httpx2.MockTransport):
nothing here reaches the network or a real backend.
"""

import json

import httpx2
import pytest
from mcp import Client

from todo_mcp.api import TodoApi
from todo_mcp.errors import TOKEN_REJECTED
from todo_mcp.server import MAX_TODOS_PER_CALL, build_server

TOKEN = "tda_test-token"


class FakeTodoApp:
    """The parts of the todo app's API the tools use, with recorded requests."""

    def __init__(self) -> None:
        self.categories = [
            {"id": 1, "name": "Work", "color": "blue"},
            {"id": 2, "name": "Shopping", "color": "green"},
        ]
        self.todos: list[dict] = []
        self.requests: list[httpx2.Request] = []
        # Set to answer every request with this status and body instead
        self.failure: tuple[int, dict] | None = None
        # Network errors to raise before answering
        self.drop_connections = 0

    def _todo(self, body: dict, todo_id: int) -> dict:
        category = next(
            (c for c in self.categories if c["id"] == body.get("categoryId")), None
        )
        due_time = body.get("dueTime")
        return {
            "id": todo_id,
            "title": body["title"],
            "description": body.get("description"),
            "completed": body.get("completed", False),
            "dueDate": body.get("dueDate"),
            "dueTime": f"{due_time}:00" if due_time else None,
            "categoryId": body.get("categoryId"),
            "category": category,
            "reminderOffsetMinutes": body.get("reminderOffsetMinutes"),
        }

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.drop_connections:
            self.drop_connections -= 1
            raise httpx2.ConnectError("connection refused", request=request)
        self.requests.append(request)
        if self.failure:
            status, body = self.failure
            return httpx2.Response(status, json=body)

        path, method = request.url.path, request.method
        if path == "/categories" and method == "GET":
            return httpx2.Response(200, json=self.categories)
        if path == "/todos" and method == "GET":
            return httpx2.Response(200, json=self.todos)
        if path == "/todos" and method == "POST":
            todo = self._todo(json.loads(request.content), len(self.todos) + 1)
            self.todos.append(todo)
            return httpx2.Response(201, json=todo)
        if path.startswith("/todos/"):
            todo_id = int(path.rsplit("/", 1)[1])
            todo = next((t for t in self.todos if t["id"] == todo_id), None)
            if todo is None:
                return httpx2.Response(
                    404, json={"detail": {"messageCode": "TODO_NOT_FOUND"}}
                )
            if method == "PUT":
                changes = json.loads(request.content)
                merged = {**todo, **changes}
                if "dueTime" in changes:
                    merged["dueTime"] = changes["dueTime"]
                else:
                    merged["dueTime"] = (todo["dueTime"] or "")[:5] or None
                todo.update(self._todo(merged, todo_id))
            return httpx2.Response(200, json=todo)
        return httpx2.Response(404, json={"detail": "Not Found"})

    def writes(self) -> list[dict]:
        return [
            json.loads(r.content) for r in self.requests if r.method in ("POST", "PUT")
        ]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def app() -> FakeTodoApp:
    return FakeTodoApp()


@pytest.fixture
async def client(app: FakeTodoApp):
    http = httpx2.AsyncClient(
        base_url="http://todo.test",
        headers={"Authorization": f"Bearer {TOKEN}"},
        transport=httpx2.MockTransport(app.handle),
    )
    async with Client(build_server(TodoApi(http))) as c:
        yield c
    await http.aclose()


def _error(result) -> str:
    assert result.is_error
    return result.content[0].text


@pytest.mark.anyio
async def test_tools(client):
    tools = {tool.name for tool in (await client.list_tools()).tools}

    # No tool deletes anything.
    assert tools == {
        "add_todo",
        "add_todos",
        "list_todos",
        "complete_todo",
        "update_todo",
        "list_categories",
    }


@pytest.mark.anyio
async def test_add_todo(client, app):
    result = await client.call_tool(
        "add_todo",
        {
            "title": "  Send the invoice ",
            "description": "For November",
            "due_date": "2027-01-10",
            "due_time": "14:30",
            "category": "work",
            "reminder_minutes_before": 60,
        },
    )

    assert not result.is_error
    assert result.structured_content == {
        "id": 1,
        "title": "Send the invoice",
        "description": "For November",
        "completed": False,
        "due_date": "2027-01-10",
        "due_time": "14:30",
        "category": "Work",
        "reminder_minutes_before": 60,
    }
    (body,) = app.writes()
    assert body["categoryId"] == 1
    assert body["dueTime"] == "14:30"
    assert body["clientId"]
    assert all(r.headers["authorization"] == f"Bearer {TOKEN}" for r in app.requests)


@pytest.mark.anyio
async def test_add_todo_with_unknown_category_adds_nothing(client, app):
    result = await client.call_tool(
        "add_todo", {"title": "Buy milk", "category": "Groceries"}
    )

    assert "Their categories: Work, Shopping" in _error(result)
    assert app.writes() == []


@pytest.mark.anyio
async def test_due_time_needs_a_date(client, app):
    result = await client.call_tool("add_todo", {"title": "Call", "due_time": "09:00"})

    assert "needs a due date" in _error(result)
    assert app.writes() == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "arguments",
    [
        {"title": ""},
        {"title": "x" * 201},
        {"title": "Call", "reminder_minutes_before": 30},
        {"title": "Call", "due_date": "next friday"},
    ],
)
async def test_add_todo_validates_arguments(client, app, arguments):
    result = await client.call_tool("add_todo", arguments)

    assert result.is_error
    assert app.writes() == []


@pytest.mark.anyio
async def test_add_todos(client, app):
    result = await client.call_tool(
        "add_todos",
        {"todos": [{"title": "First"}, {"title": "Second", "category": "Shopping"}]},
    )

    assert [t["title"] for t in result.structured_content["result"]] == [
        "First",
        "Second",
    ]
    assert [t["categoryId"] for t in app.writes()] == [None, 2]
    # Every create has its own clientId, so two tasks are never taken for one.
    assert len({t["clientId"] for t in app.writes()}) == 2


@pytest.mark.anyio
async def test_add_todos_limit(client, app):
    todos = [{"title": f"Task {i}"} for i in range(MAX_TODOS_PER_CALL + 1)]

    result = await client.call_tool("add_todos", {"todos": todos})

    assert result.is_error
    assert app.writes() == []


@pytest.mark.anyio
async def test_list_todos_filters(client):
    for title, category in [
        ("Write report", "Work"),
        ("Buy milk", "Shopping"),
        ("Report bug", None),
    ]:
        await client.call_tool("add_todo", {"title": title, "category": category})
    await client.call_tool("complete_todo", {"todo_id": 1})

    async def titles(**arguments) -> list[str]:
        result = await client.call_tool("list_todos", arguments)
        return [t["title"] for t in result.structured_content["result"]]

    assert await titles() == ["Buy milk", "Report bug"]
    assert await titles(status="completed") == ["Write report"]
    assert await titles(status="all", query="REPORT") == ["Write report", "Report bug"]
    assert await titles(category="shopping") == ["Buy milk"]


@pytest.mark.anyio
async def test_complete_and_reopen(client, app):
    await client.call_tool("add_todo", {"title": "Buy milk"})

    done = await client.call_tool("complete_todo", {"todo_id": 1})
    reopened = await client.call_tool(
        "complete_todo", {"todo_id": 1, "completed": False}
    )

    assert done.structured_content["completed"] is True
    assert reopened.structured_content["completed"] is False
    assert app.writes()[1:] == [{"completed": True}, {"completed": False}]


@pytest.mark.anyio
async def test_update_todo_changes_only_given_fields(client, app):
    await client.call_tool("add_todo", {"title": "Buy milk", "due_date": "2027-01-10"})

    result = await client.call_tool(
        "update_todo", {"todo_id": 1, "due_time": "18:00", "category": "Shopping"}
    )

    assert app.writes()[-1] == {"dueTime": "18:00", "categoryId": 2}
    assert result.structured_content["due_time"] == "18:00"
    assert result.structured_content["category"] == "Shopping"


@pytest.mark.anyio
async def test_update_todo_without_fields(client, app):
    await client.call_tool("add_todo", {"title": "Buy milk"})

    result = await client.call_tool("update_todo", {"todo_id": 1})

    assert "Nothing to change" in _error(result)


@pytest.mark.anyio
async def test_unknown_todo(client):
    result = await client.call_tool("complete_todo", {"todo_id": 42})

    assert "No task with this id" in _error(result)


@pytest.mark.anyio
async def test_rejected_token(client, app):
    app.failure = (401, {"detail": "Could not validate credentials"})

    result = await client.call_tool("list_todos", {})

    assert _error(result).endswith(TOKEN_REJECTED)


@pytest.mark.anyio
async def test_read_only_token(client, app):
    app.failure = (403, {"detail": {"messageCode": "API_TOKEN_SCOPE_MISSING"}})

    result = await client.call_tool("add_todo", {"title": "Buy milk"})

    assert "may only read tasks" in _error(result)


@pytest.mark.anyio
async def test_other_errors_name_the_status(client, app):
    app.failure = (500, {"detail": "Internal Server Error"})

    result = await client.call_tool("list_categories", {})

    assert "answered 500" in _error(result)


@pytest.mark.anyio
async def test_retry_after_a_network_error_keeps_the_client_id(client, app):
    app.drop_connections = 1

    result = await client.call_tool("add_todo", {"title": "Buy milk"})

    assert not result.is_error
    assert len(app.todos) == 1


@pytest.mark.anyio
async def test_unreachable_app(client, app):
    app.drop_connections = 2

    result = await client.call_tool("list_todos", {})

    assert "cannot be reached" in _error(result)


def test_from_env_needs_an_api_token(monkeypatch):
    monkeypatch.setenv("TODO_API_TOKEN", "eyJhbGciOi.jwt.token")

    with pytest.raises(RuntimeError, match="Settings → API tokens"):
        TodoApi.from_env()


def test_from_env(monkeypatch):
    monkeypatch.setenv("TODO_API_TOKEN", f" {TOKEN}\n")
    monkeypatch.setenv("TODO_API_URL", "https://todo.example.com/")

    api = TodoApi.from_env()

    assert str(api._client.base_url) == "https://todo.example.com"
    assert api._client.headers["authorization"] == f"Bearer {TOKEN}"


@pytest.mark.anyio
async def test_update_due_time_needs_a_date(client, app):
    await client.call_tool("add_todo", {"title": "Buy milk"})

    result = await client.call_tool("update_todo", {"todo_id": 1, "due_time": "18:00"})

    assert "needs a due date" in _error(result)
    assert len(app.writes()) == 1
