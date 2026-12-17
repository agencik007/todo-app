"""
Errors of the todo app's API, worded for the model that called the tool.
"""

import httpx2
from mcp.server.mcpserver.exceptions import ToolError

TOKEN_REJECTED = (
    "The todo app rejected the API token: it is wrong, expired or was revoked "
    "(a password reset also revokes tokens). Ask the user to create a new token "
    "in the app under Settings → API tokens and put it in this MCP server's "
    "configuration (TODO_API_TOKEN, or the Authorization header of the remote "
    "server)."
)

# What the model is told for the API's message codes it can do something about
MESSAGES = {
    "API_TOKEN_SCOPE_MISSING": (
        "This API token may only read tasks. Ask the user for a token with "
        "“Read and change tasks” access."
    ),
    "TODO_NOT_FOUND": "No task with this id. List the tasks to find the right id.",
    "CATEGORY_NOT_FOUND": "No such category. List the categories to pick one.",
    "TODO_DUE_TIME_WITHOUT_DATE": "A due time needs a due date.",
    "REMINDER_WITHOUT_DATE": "A reminder needs a due date.",
    "REMINDER_INVALID_OFFSET": (
        "This reminder is not available. With a due time use 0, 15, 60 or 1440 "
        "minutes before; with a date only, 0 (9:00 on the day) or 1440."
    ),
}


class TodoApiError(ToolError):
    """A failed call to the todo app; its message is shown to the model."""

    @classmethod
    def unreachable(cls, base_url: str) -> "TodoApiError":
        return cls(
            f"The todo app at {base_url} cannot be reached. Tell the user: it may "
            "be down, or TODO_API_URL of this MCP server does not point to its API."
        )

    @classmethod
    def from_response(cls, response: httpx2.Response) -> "TodoApiError":
        if response.status_code == 401:
            return cls(TOKEN_REJECTED)
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        code = detail.get("messageCode") if isinstance(detail, dict) else None
        if code in MESSAGES:
            return cls(MESSAGES[code])
        if response.status_code == 429:
            return cls("Too many requests to the todo app. Wait a minute and retry.")
        return cls(
            f"The todo app answered {response.status_code}: {code or detail or response.text}"
        )
