"""
Client for the todo app's REST API, authenticated with an API token.
"""

import os
import uuid
from collections.abc import Generator
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any

import httpx2
from mcp.server.auth.middleware.auth_context import get_access_token

from todo_mcp.errors import TodoApiError

DEFAULT_API_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 15


class TodoApi:
    """The few endpoints the MCP tools need, with the token in every request."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self._client = client

    @classmethod
    def from_env(cls) -> "TodoApi":
        """
        Build the client from TODO_API_URL and TODO_API_TOKEN.

        Raises:
            RuntimeError: If TODO_API_TOKEN is missing or not an API token.
        """
        token = os.getenv("TODO_API_TOKEN", "").strip()
        if not token.startswith("tda_"):
            raise RuntimeError(
                "Set TODO_API_TOKEN to an API token (tda_...) created in the todo "
                "app under Settings → API tokens."
            )
        base_url = os.getenv("TODO_API_URL", DEFAULT_API_URL).rstrip("/")
        return cls(
            httpx2.AsyncClient(
                base_url=base_url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=TIMEOUT_SECONDS,
            )
        )

    @classmethod
    def for_mcp_requests(
        cls, base_url: str, transport: httpx2.AsyncBaseTransport | None = None
    ) -> "TodoApi":
        """
        One client for every user of the HTTP server: each call carries the API
        token of the MCP request it serves (`transport` is for tests).
        """
        return cls(
            httpx2.AsyncClient(
                base_url=base_url.rstrip("/"),
                auth=McpRequestToken(),
                # Store no cookies: a cookie set in one user's response would
                # go out with the next user's request.
                cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
                timeout=TIMEOUT_SECONDS,
                transport=transport,
            )
        )

    @property
    def base_url(self) -> str:
        return str(self._client.base_url)

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Send a request; one retry on a network error (writes carry a clientId)."""
        for attempt in range(2):
            try:
                response = await self._client.request(method, path, **kwargs)
                break
            except httpx2.TransportError as error:
                if attempt == 1:
                    raise TodoApiError.unreachable(self.base_url) from error
        if response.is_error:
            raise TodoApiError.from_response(response)
        return response.json()

    async def list_todos(self) -> list[dict]:
        return await self._request("GET", "/todos")

    async def get_todo(self, todo_id: int) -> dict:
        return await self._request("GET", f"/todos/{todo_id}")

    async def create_todo(self, body: dict) -> dict:
        # The same clientId on the retry: the API returns the task it already
        # created instead of a duplicate.
        return await self._request(
            "POST", "/todos", json={**body, "clientId": str(uuid.uuid4())}
        )

    async def update_todo(self, todo_id: int, body: dict) -> dict:
        return await self._request("PUT", f"/todos/{todo_id}", json=body)

    async def list_categories(self) -> list[dict]:
        return await self._request("GET", "/categories")


class McpRequestToken(httpx2.Auth):
    """Sends each call with the API token of the current MCP request."""

    def auth_flow(
        self, request: httpx2.Request
    ) -> Generator[httpx2.Request, httpx2.Response, None]:
        access_token = get_access_token()
        if access_token is None:
            # The HTTP server answers 401 before a tool runs without a token.
            raise RuntimeError("No API token in this MCP request")
        request.headers["Authorization"] = f"Bearer {access_token.token}"
        yield request
