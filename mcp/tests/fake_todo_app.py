"""
A fake of the todo app's API for the MCP tests (an httpx2.MockTransport
handler): nothing here reaches the network or a real backend.
"""

import json

import httpx2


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
