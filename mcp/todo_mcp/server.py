"""
MCP server that lets Claude (or any MCP client) read, add and complete tasks
in the todo app, through an API token.

Run it with TODO_API_URL and TODO_API_TOKEN set; MCP clients such as Claude
Desktop start it as a subprocess and talk to it over stdio. `http_server.py`
serves the same tools over HTTP.
"""

from datetime import date, time
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from todo_mcp.api import TodoApi
from todo_mcp.errors import TodoApiError

MAX_TODOS_PER_CALL = 20

INSTRUCTIONS = """\
Tools for the user's todo app. When the conversation produces a concrete \
action item for the user (something they should do, buy, check, call or \
finish), add it with add_todo, or add_todos for several. Use a short, \
actionable title and keep details in the description. Set due_date (and \
due_time) only when a time was mentioned or agreed. Use an existing category \
(list_categories) when one clearly fits; otherwise leave it empty. Before \
adding, check list_todos so the same task is not added twice. After adding, \
tell the user in one line what was added."""

Title = Annotated[
    str,
    Field(min_length=1, max_length=200, description="Short, actionable task title."),
]
Description = Annotated[
    str | None, Field(max_length=2000, description="Details, links or context.")
]
DueDate = Annotated[date | None, Field(description="Due date, YYYY-MM-DD.")]
DueTime = Annotated[
    time | None, Field(description="Due time, HH:MM, local; needs due_date.")
]
CategoryName = Annotated[
    str | None,
    Field(description="Name of one of the user's categories (list_categories)."),
]
ReminderMinutes = Annotated[
    Literal[0, 15, 60, 1440] | None,
    Field(
        description=(
            "Remind the user this many minutes before the due moment. Needs "
            "due_date; with a date only, 0 means 9:00 on the day."
        )
    ),
]


class NewTodo(BaseModel):
    """A task to add."""

    title: Title
    description: Description = None
    due_date: DueDate = None
    due_time: DueTime = None
    category: CategoryName = None
    reminder_minutes_before: ReminderMinutes = None


class TodoItem(BaseModel):
    """A task as stored in the todo app."""

    id: int
    title: str
    description: str | None = None
    completed: bool
    due_date: date | None = None
    due_time: str | None = Field(default=None, description="HH:MM")
    category: str | None = None
    reminder_minutes_before: int | None = None

    @classmethod
    def from_api(cls, todo: dict) -> "TodoItem":
        due_time = todo.get("dueTime")
        category = todo.get("category")
        return cls(
            id=todo["id"],
            title=todo["title"],
            description=todo.get("description"),
            completed=todo["completed"],
            due_date=todo.get("dueDate"),
            due_time=due_time[:5] if due_time else None,
            category=category["name"] if category else None,
            reminder_minutes_before=todo.get("reminderOffsetMinutes"),
        )


class Category(BaseModel):
    """One of the user's categories."""

    name: str
    color: str


async def _category_id(api: TodoApi, name: str | None) -> int | None:
    """The id of the user's category with this name (any letter case)."""
    if name is None or not name.strip():
        return None
    categories = await api.list_categories()
    wanted = name.strip().casefold()
    for category in categories:
        if category["name"].casefold() == wanted:
            return category["id"]
    names = ", ".join(c["name"] for c in categories) or "none"
    raise TodoApiError(
        f"The user has no category named “{name}”. Their categories: {names}. "
        "Pick one of them or leave the category empty."
    )


def _todo_body(todo: NewTodo, category_id: int | None) -> dict:
    """The API's create/update body for the given fields."""
    return {
        "title": todo.title.strip(),
        "description": todo.description,
        "dueDate": todo.due_date.isoformat() if todo.due_date else None,
        "dueTime": todo.due_time.strftime("%H:%M") if todo.due_time else None,
        "categoryId": category_id,
        "reminderOffsetMinutes": todo.reminder_minutes_before,
    }


def build_server(api: TodoApi, **options: Any) -> MCPServer:
    """
    The MCP server, with every tool calling the todo app through `api`;
    `options` go to `MCPServer` (the HTTP server's authentication).
    """
    mcp = MCPServer("todo-app", instructions=INSTRUCTIONS, **options)

    async def create(todo: NewTodo) -> TodoItem:
        if todo.due_time is not None and todo.due_date is None:
            raise TodoApiError("A due time needs a due date.")
        body = _todo_body(todo, await _category_id(api, todo.category))
        return TodoItem.from_api(await api.create_todo(body))

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
    async def add_todo(
        title: Title,
        description: Description = None,
        due_date: DueDate = None,
        due_time: DueTime = None,
        category: CategoryName = None,
        reminder_minutes_before: ReminderMinutes = None,
    ) -> TodoItem:
        """Add a task to the user's todo list."""
        return await create(
            NewTodo(
                title=title,
                description=description,
                due_date=due_date,
                due_time=due_time,
                category=category,
                reminder_minutes_before=reminder_minutes_before,
            )
        )

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
    async def add_todos(
        todos: Annotated[
            list[NewTodo],
            Field(min_length=1, max_length=MAX_TODOS_PER_CALL),
        ],
    ) -> list[TodoItem]:
        """Add several tasks at once, in the given order."""
        return [await create(todo) for todo in todos]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    async def list_todos(
        status: Annotated[
            Literal["open", "completed", "all"],
            Field(description="Which tasks to list."),
        ] = "open",
        query: Annotated[
            str | None,
            Field(description="Only tasks whose title or description contains this."),
        ] = None,
        category: CategoryName = None,
    ) -> list[TodoItem]:
        """List the user's tasks in their order, open ones by default."""
        todos = [TodoItem.from_api(todo) for todo in await api.list_todos()]
        if status != "all":
            todos = [t for t in todos if t.completed == (status == "completed")]
        if query:
            needle = query.casefold()
            todos = [
                t
                for t in todos
                if needle in t.title.casefold()
                or needle in (t.description or "").casefold()
            ]
        if category:
            wanted = category.strip().casefold()
            todos = [t for t in todos if (t.category or "").casefold() == wanted]
        return todos

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
    async def complete_todo(
        todo_id: Annotated[int, Field(description="The task's id (list_todos).")],
        completed: Annotated[
            bool, Field(description="False reopens a completed task.")
        ] = True,
    ) -> TodoItem:
        """Mark a task as completed (or open it again)."""
        return TodoItem.from_api(
            await api.update_todo(todo_id, {"completed": completed})
        )

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
    async def update_todo(
        todo_id: Annotated[int, Field(description="The task's id (list_todos).")],
        title: Title | None = None,
        description: Description = None,
        due_date: DueDate = None,
        due_time: DueTime = None,
        category: CategoryName = None,
    ) -> TodoItem:
        """Change a task. Only the fields given are changed."""
        body: dict = {}
        if title is not None:
            body["title"] = title.strip()
        if description is not None:
            body["description"] = description
        if due_date is not None:
            body["dueDate"] = due_date.isoformat()
        if due_time is not None:
            if (
                due_date is None
                and (await api.get_todo(todo_id)).get("dueDate") is None
            ):
                raise TodoApiError("A due time needs a due date.")
            body["dueTime"] = due_time.strftime("%H:%M")
        if category is not None:
            body["categoryId"] = await _category_id(api, category)
        if not body:
            raise TodoApiError("Nothing to change: give at least one field.")
        return TodoItem.from_api(await api.update_todo(todo_id, body))

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    async def list_categories() -> list[Category]:
        """List the user's categories, in their order."""
        return [
            Category(name=c["name"], color=c["color"])
            for c in await api.list_categories()
        ]

    return mcp


def main() -> None:
    """Entry point: serve the tools over stdio."""
    build_server(TodoApi.from_env()).run()


if __name__ == "__main__":
    main()
