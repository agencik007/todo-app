# Agent Guidelines — MCP server

> Rules for work inside `mcp/`. Read them together with the root [`AGENTS.md`](../AGENTS.md) (commands, workflow, Git, README rules), which always applies.

---

## What it is

`mcp/` is a small Python package (`todo_mcp`) that exposes the todo app to MCP clients. The same tools run in two modes, and both call the app's REST API with an API token:

- **stdio** (`todo-mcp`): Claude Desktop starts it on the user's computer as a subprocess, with one user's token in `TODO_API_TOKEN` (and `TODO_API_URL`). Setup for users: the README's _Claude Desktop (MCP server)_ section.
- **Streamable HTTP** (`todo-mcp-http`): the `mcp` service of the Docker stack, served at `/mcp` next to the API, for remote clients such as Claude Code. Every request carries its own token (`Authorization: Bearer tda_...`) and acts on that token's owner. Setup for users: the README's _Claude Code (remote MCP server)_ section.

Files:

- `todo_mcp/api.py` — `TodoApi`, the only place that talks HTTP (`httpx2`, the client the MCP SDK itself depends on). `from_env()` builds the stdio client with one fixed token; `for_mcp_requests()` builds the HTTP server's single client, whose `McpRequestToken` auth sends each call with the token of the MCP request it serves (`get_access_token()`).
- `todo_mcp/errors.py` — `TodoApiError`, which turns API failures into messages the model can act on.
- `todo_mcp/server.py` — `build_server(api)` registers the tools; `main()` serves them over stdio.
- `todo_mcp/http_server.py` — `create_app()` wraps `build_server()` in the SDK's Streamable HTTP app; `main()` runs it with uvicorn.

## Rules

- **Exception to Docker-first:** develop this package on the host, in a virtualenv: `cd mcp && pip install -e ".[dev]"`, then `ruff check .`, `ruff format .` and `python -m pytest`. CI runs the same in the `mcp` job. The HTTP mode also runs in Docker: `docker/Dockerfile.mcp` builds the `mcp` service of `docker/docker-compose.yml` (port `8001`, loopback only, `TODO_API_URL=http://backend:8000` over `todo-network`; `MCP_ALLOWED_HOSTS` comes from the backend's `ALLOWED_HOSTS`). `make dev` builds it without hot-reload: after a change, rebuild just this service with `DC up -d --build --no-deps mcp` (`DC` as in the root `AGENTS.md`); `make logs-mcp` shows its log. The e2e stack runs it too (`e2e/tests/mcp.spec.ts`).
- **Only API tokens, only the API.** The server never reads the database or imports backend code; anything it needs goes through an endpoint that accepts API tokens (`todos_reader` / `todos_writer`, see `backend/AGENTS.md`). A tool that needs a new endpoint needs that endpoint first.
- **No destructive tools.** There is no delete tool on purpose: the model acts on the user's behalf, sometimes on text it read elsewhere. Give a new tool `ToolAnnotations` (`read_only_hint`, `destructive_hint`).
- **Tool texts are prompts.** Docstrings, `Field(description=...)`, `INSTRUCTIONS` and `TodoApiError` messages are read by the model: keep them short, in English, and say what to do next (which tool to call, what to ask the user).
- **Expected failures raise `TodoApiError`** (a `ToolError`): the model sees the message. Anything else reaches it only as "Error executing tool".
- **Creates carry a fresh `clientId`**, reused by the retry in `TodoApi._request`, so a lost response never duplicates a task.
- **HTTP mode keeps no state between requests or users.** It runs with `stateless_http=True` (no session in memory, so restarts, deploys and several processes lose nothing, and a tool always sees the token of the request it serves) and one shared `httpx2` client that stores no cookies. Anything that would hold per-user data across requests (a cache, a session, a client with a token in its headers) breaks that rule.
- **The HTTP server never decides whether a token is valid.** `ApiTokenVerifier` only lets through bearer tokens that look like API tokens (`tda_...`, anything else gets `401` before a tool runs); the API checks the token on the first call, and `TodoApiError` tells the model when it refuses it. Don't log tokens or headers.
- **HTTP hardening lives in `create_app()`:** allowed `Host` names (`MCP_ALLOWED_HOSTS`, `421` otherwise), no browser `Origin` (`403`), and `MAX_REQUEST_BODY_SIZE` (`413`). Keep the body limit above the largest legitimate call (`add_todos` at its maximum).
- **Tests** never reach the network or a backend: `tests/test_server.py` calls the tools through the SDK's in-memory `Client`, and `tests/test_http.py` through a real MCP client over HTTP against the ASGI app (`httpx2.ASGITransport`); both run against `FakeTodoApp` (`tests/fake_todo_app.py`, an `httpx2.MockTransport` handler). A change to the HTTP mode needs a test there: two users at once, the token checks, the hardening above.
- **Versions:** `mcp` is pinned in `pyproject.toml` and every dependency in `uv.lock`, which both `uv run` (the README's Claude Desktop config) and the Docker image (`uv sync --locked`) install; after changing dependencies run `uv lock` and commit both (Dependabot does it for its bumps). Keep `requires-python` in step with the `python-version` of the `mcp` CI job and the Python base image of `docker/Dockerfile.mcp`.
