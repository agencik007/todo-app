"""
The MCP server over Streamable HTTP, for remote clients such as Claude Code:
the same tools as the stdio server, at /mcp. Every request carries an API token
(`Authorization: Bearer tda_...`) and acts on its owner's tasks.

Settings (environment variables):
  TODO_API_URL       the API (in Docker: http://backend:8000, the internal network)
  MCP_ALLOWED_HOSTS  comma-separated host names clients reach this server at
                     (default localhost,127.0.0.1); any other Host gets 421
  MCP_HOST, MCP_PORT where to listen (default 127.0.0.1:8001)
"""

import hashlib
import os

import uvicorn
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from todo_mcp.api import DEFAULT_API_URL, TodoApi
from todo_mcp.server import build_server

MCP_PATH = "/mcp"
DEFAULT_ALLOWED_HOSTS = "localhost,127.0.0.1"
DEFAULT_PORT = 8001
# The largest legitimate call, add_todos with 20 tasks of 2,200 characters
# (JSON-escaped), is about 300 KB.
MAX_REQUEST_BODY_SIZE = 1024 * 1024


class ApiTokenVerifier:
    """
    Lets requests with an API token (tda_...) through; the API itself checks
    the token on the first call, so its rules live in one place (the backend).
    Anything else gets 401 before a tool runs.
    """

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token.startswith("tda_"):
            return None
        # The SDK tells callers apart by client_id; a hash keeps the token out
        # of anything that logs or compares it.
        client_id = hashlib.sha256(token.encode()).hexdigest()
        return AccessToken(token=token, client_id=client_id, scopes=[])


def create_app(api: TodoApi, allowed_hosts: list[str]) -> Starlette:
    """
    The ASGI app serving the tools at /mcp, `api` being a client from
    `TodoApi.for_mcp_requests`.
    """
    server = build_server(
        api,
        token_verifier=ApiTokenVerifier(),
        # The SDK requires these with a token verifier. Without
        # resource_server_url it publishes no OAuth metadata, so clients don't
        # look for an authorization server that doesn't exist.
        auth=AuthSettings(issuer_url=api.base_url, resource_server_url=None),
    )
    return server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        # Every request stands alone: no session in memory to lose on a
        # restart or a deploy, and the tools always see the token of the
        # request they serve. Nothing here needs a session (no sampling,
        # elicitation or resumable streams).
        stateless_http=True,
        # Plain JSON answers instead of an SSE stream per request.
        json_response=True,
        max_request_body_size=MAX_REQUEST_BODY_SIZE,
        # DNS rebinding protection: only the server's own host names, and no
        # browser origins (MCP clients send no Origin header).
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[h for host in allowed_hosts for h in (host, f"{host}:*")],
            allowed_origins=[],
        ),
    )


def _allowed_hosts() -> list[str]:
    raw = os.getenv("MCP_ALLOWED_HOSTS") or DEFAULT_ALLOWED_HOSTS
    hosts = [host.strip() for host in raw.split(",") if host.strip()]
    if not hosts:
        raise RuntimeError("MCP_ALLOWED_HOSTS must list at least one host name.")
    return hosts


def main() -> None:
    """Entry point (`todo-mcp-http`): serve the tools over Streamable HTTP."""
    api_url = os.getenv("TODO_API_URL", DEFAULT_API_URL)
    app = create_app(TodoApi.for_mcp_requests(api_url), _allowed_hosts())
    uvicorn.run(
        app,
        host=os.getenv("MCP_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_PORT", DEFAULT_PORT)),
    )


if __name__ == "__main__":
    main()
