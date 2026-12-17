# Agent Guidelines — MCP server

> Rules for work inside `mcp/`. Read them together with the root [`AGENTS.md`](../AGENTS.md) (commands, workflow, Git, README rules), which always applies.

---

## What it is

`mcp/` is a small Python package (`todo_mcp`) that exposes the todo app to MCP clients such as Claude Desktop. It is **not** part of the Docker stack: Claude Desktop starts it on the user's computer as a subprocess (stdio transport), and it calls the app's REST API with an API token (`TODO_API_URL`, `TODO_API_TOKEN`). Setup for users is in the README's _Claude Desktop (MCP server)_ section.

- `todo_mcp/api.py` — `TodoApi`, the only place that talks HTTP (`httpx2`, the client the MCP SDK itself depends on).
- `todo_mcp/errors.py` — `TodoApiError`, which turns API failures into messages the model can act on.
- `todo_mcp/server.py` — `build_server(api)` registers the tools; `main()` serves them over stdio.

## Rules

- **Exception to Docker-first:** this package runs on the host. Develop it in a virtualenv: `cd mcp && pip install -e ".[dev]"`, then `ruff check .`, `ruff format .` and `python -m pytest`. CI runs the same in the `mcp` job.
- **Only API tokens, only the API.** The server never reads the database or imports backend code; anything it needs goes through an endpoint that accepts API tokens (`todos_reader` / `todos_writer`, see `backend/AGENTS.md`). A tool that needs a new endpoint needs that endpoint first.
- **No destructive tools.** There is no delete tool on purpose: the model acts on the user's behalf, sometimes on text it read elsewhere. Give a new tool `ToolAnnotations` (`read_only_hint`, `destructive_hint`).
- **Tool texts are prompts.** Docstrings, `Field(description=...)`, `INSTRUCTIONS` and `TodoApiError` messages are read by the model: keep them short, in English, and say what to do next (which tool to call, what to ask the user).
- **Expected failures raise `TodoApiError`** (a `ToolError`): the model sees the message. Anything else reaches it only as "Error executing tool".
- **Creates carry a fresh `clientId`**, reused by the retry in `TodoApi._request`, so a lost response never duplicates a task.
- **Tests** call the tools through the SDK's in-memory `Client` against `FakeTodoApp` (an `httpx2.MockTransport`) in `tests/test_server.py`; they never reach the network or a backend.
- **Versions:** `mcp` is pinned in `pyproject.toml` and every dependency in `uv.lock`, which `uv run` (the README's Claude Desktop config) installs; after changing dependencies run `uv lock` and commit both (Dependabot does it for its bumps). Keep `requires-python` in step with the `python-version` of the `mcp` CI job.
