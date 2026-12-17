"""
Tests for the HTTP server (`todo-mcp-http`): MCP clients talk to the ASGI app
over HTTP, and the app calls a fake todo API that knows two users by their API
tokens. Nothing here reaches the network or a real backend.
"""

from contextlib import asynccontextmanager

import anyio
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from starlette.applications import Starlette

from tests.fake_todo_app import FakeTodoApp
from todo_mcp.api import TodoApi
from todo_mcp.errors import TOKEN_REJECTED
from todo_mcp.http_server import MAX_REQUEST_BODY_SIZE, _allowed_hosts, create_app

ALICE = "tda_alice"
BOB = "tda_bob"
SERVER_URL = "http://localhost:8001/mcp"
JSON_RPC_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


class FakeUsers:
    """The todo API, with a FakeTodoApp per API token; other tokens get 401."""

    def __init__(self) -> None:
        self.apps = {ALICE: FakeTodoApp(), BOB: FakeTodoApp()}
        self.requests: list[httpx2.Request] = []
        # Set to send this Set-Cookie header with every answer
        self.set_cookie: str | None = None

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token not in self.apps:
            return httpx2.Response(
                401, json={"detail": "Could not validate credentials"}
            )
        response = self.apps[token].handle(request)
        if self.set_cookie:
            response.headers["set-cookie"] = self.set_cookie
        return response

    def titles(self, token: str) -> list[str]:
        return [todo["title"] for todo in self.apps[token].todos]


@pytest.fixture
def users() -> FakeUsers:
    return FakeUsers()


@pytest.fixture
async def server(users: FakeUsers):
    api = TodoApi.for_mcp_requests(
        "http://backend:8000/", transport=httpx2.MockTransport(users.handle)
    )
    app = create_app(api, allowed_hosts=["localhost", "todo.example.com"])
    async with app.router.lifespan_context(app):
        yield app


def _http(server: Starlette, token: str | None, **headers: str) -> httpx2.AsyncClient:
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=server), headers=headers
    )


@asynccontextmanager
async def connect(server: Starlette, token: str):
    """An MCP client session over HTTP, sending `token` with every request."""
    async with (
        _http(server, token) as http,
        Client(streamable_http_client(SERVER_URL, http_client=http)) as client,
    ):
        yield client


async def post(
    server: Starlette, body: dict, token: str | None = ALICE, **headers: str
) -> httpx2.Response:
    """One raw JSON-RPC request."""
    async with _http(server, token, **JSON_RPC_HEADERS, **headers) as http:
        return await http.post(SERVER_URL, json=body)


@pytest.mark.anyio
async def test_tools_over_http(server, users):
    async with connect(server, ALICE) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        result = await client.call_tool(
            "add_todo", {"title": "Buy milk", "category": "Shopping"}
        )

    assert tools == {
        "add_todo",
        "add_todos",
        "list_todos",
        "complete_todo",
        "update_todo",
        "list_categories",
    }
    assert not result.is_error
    assert result.structured_content["category"] == "Shopping"
    assert users.titles(ALICE) == ["Buy milk"]
    assert users.titles(BOB) == []
    # The API is called at TODO_API_URL with the caller's token.
    assert {str(r.url.copy_with(path="/")) for r in users.requests} == {
        "http://backend:8000/"
    }
    assert {r.headers["authorization"] for r in users.requests} == {f"Bearer {ALICE}"}


@pytest.mark.anyio
async def test_each_request_acts_for_its_token(server, users):
    async def add(token: str, title: str) -> None:
        async with connect(server, token) as client:
            result = await client.call_tool("add_todo", {"title": title})
            assert not result.is_error

    # Concurrent requests of both users: none may borrow the other's token.
    async with anyio.create_task_group() as tg:
        for i in range(5):
            tg.start_soon(add, ALICE, f"Alice {i}")
            tg.start_soon(add, BOB, f"Bob {i}")

    assert sorted(users.titles(ALICE)) == [f"Alice {i}" for i in range(5)]
    assert sorted(users.titles(BOB)) == [f"Bob {i}" for i in range(5)]
    async with connect(server, BOB) as client:
        listed = await client.call_tool("list_todos", {})
    assert sorted(t["title"] for t in listed.structured_content["result"]) == [
        f"Bob {i}" for i in range(5)
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "authorization",
    [None, "Bearer eyJhbGciOi.jwt.token", "Basic dGRhX2FsaWNl", ALICE],
)
async def test_requests_without_an_api_token_get_401(server, users, authorization):
    headers = {"Authorization": authorization} if authorization else {}

    response = await post(
        server,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        token=None,
        **headers,
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer ")
    assert users.requests == []


@pytest.mark.anyio
async def test_token_rejected_by_the_api(server):
    # The server only checks that a token looks like one; the API decides.
    async with connect(server, "tda_revoked") as client:
        result = await client.call_tool("list_todos", {})

    assert result.is_error
    assert result.content[0].text.endswith(TOKEN_REJECTED)


@pytest.mark.anyio
@pytest.mark.parametrize("version", ["2025-06-18", "2025-11-25"])
async def test_handshake_protocol_versions(server, users, version):
    # Clients such as Claude Code may still speak a version with the
    # initialize handshake; each request stands alone there too.
    initialize = await post(
        server,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": version,
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        },
    )
    call = await post(
        server,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "add_todo", "arguments": {"title": "Call Bob"}},
        },
        **{"MCP-Protocol-Version": version},
    )

    assert initialize.status_code == 200
    assert initialize.json()["result"]["protocolVersion"] == version
    assert "mcp-session-id" not in initialize.headers
    assert call.status_code == 200
    assert call.json()["result"]["structuredContent"]["title"] == "Call Bob"
    assert users.titles(ALICE) == ["Call Bob"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Host": "todo.example.com"}, 200),
        ({"Host": "todo.example.com:443"}, 200),
        ({"Host": "attacker.example"}, 421),
        ({"Origin": "https://attacker.example"}, 403),
        ({"Origin": "http://localhost:4200"}, 403),
    ],
)
async def test_dns_rebinding_protection(server, headers, status):
    response = await post(
        server, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, **headers
    )

    assert response.status_code == status


@pytest.mark.anyio
async def test_request_body_limit(server, users):
    title = "x" * MAX_REQUEST_BODY_SIZE

    response = await post(
        server,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "add_todo", "arguments": {"title": title}},
        },
    )

    assert response.status_code == 413
    assert users.requests == []


@pytest.mark.anyio
async def test_no_cookies_between_users(server, users):
    users.set_cookie = "session=alice; Path=/"

    for token in (ALICE, BOB, ALICE):
        async with connect(server, token) as client:
            await client.call_tool("list_todos", {})

    assert len(users.requests) == 3
    assert all("cookie" not in r.headers for r in users.requests)


def test_allowed_hosts(monkeypatch):
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", " todo.example.com, localhost,")
    assert _allowed_hosts() == ["todo.example.com", "localhost"]

    monkeypatch.setenv("MCP_ALLOWED_HOSTS", " , ")
    with pytest.raises(RuntimeError, match="MCP_ALLOWED_HOSTS"):
        _allowed_hosts()

    monkeypatch.delenv("MCP_ALLOWED_HOSTS")
    assert _allowed_hosts() == ["localhost", "127.0.0.1"]
