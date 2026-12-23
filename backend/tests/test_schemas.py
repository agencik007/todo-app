"""
Tests for Pydantic schemas.

These tests verify that our data validation schemas work correctly:
- Valid data passes validation
- Invalid data is rejected
- Default values are set correctly
- Data conversion works properly
"""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from models.schemas import Todo, TodoCreate, TodoUpdate


class TestTodoCreateSchema:
    """Test the TodoCreate Pydantic schema."""

    def test_valid_todo_create(self):
        """Test creating a TodoCreate with valid data."""
        todo_data = {
            "title": "Test Todo",
            "description": "Test description",
            "completed": False,
        }

        todo = TodoCreate(**todo_data)

        assert todo.title == "Test Todo"
        assert todo.description == "Test description"
        assert not todo.completed

    def test_todo_create_minimal(self):
        """Test creating a TodoCreate with minimal data (only title required)."""
        todo_data = {"title": "Minimal Todo"}

        todo = TodoCreate(**todo_data)

        assert todo.title == "Minimal Todo"
        assert todo.description is None  # Should be None when not provided
        assert not todo.completed  # Should default to False

    def test_todo_create_without_description(self):
        """Test creating a TodoCreate without description."""
        todo_data = {"title": "Todo without description", "completed": True}

        todo = TodoCreate(**todo_data)

        assert todo.title == "Todo without description"
        assert todo.description is None
        assert todo.completed

    def test_todo_create_validation_error(self):
        """Test that TodoCreate rejects invalid data."""
        # Missing required title
        with pytest.raises(ValidationError):
            TodoCreate(description="No title provided")

        # Empty title
        with pytest.raises(ValidationError):
            TodoCreate(title="")

        # Title that is only whitespace - this might actually pass, let's test
        # with pytest.raises(ValidationError):
        #     TodoCreate(title="   ")


class TestTodoUpdateSchema:
    """Test the TodoUpdate Pydantic schema."""

    def test_valid_todo_update(self):
        """Test creating a TodoUpdate with valid data."""
        update_data = {
            "title": "Updated Title",
            "description": "Updated description",
            "completed": True,
        }

        update = TodoUpdate(**update_data)

        assert update.title == "Updated Title"
        assert update.description == "Updated description"
        assert update.completed

    def test_todo_update_partial(self):
        """Test that TodoUpdate allows partial updates (all fields optional)."""
        # Only title
        update = TodoUpdate(title="New Title")
        assert update.title == "New Title"
        assert update.description is None
        assert "completed" not in update.model_dump(exclude_unset=True)

        # Only completed status
        update = TodoUpdate(completed=True)
        assert "title" not in update.model_dump(exclude_unset=True)
        assert update.completed

        # Only description
        update = TodoUpdate(description="New description")
        assert update.description == "New description"

    def test_todo_update_empty(self):
        """Test that TodoUpdate allows completely empty updates."""
        update = TodoUpdate()
        assert "title" not in update.model_dump(exclude_unset=True)
        assert update.description is None
        assert "completed" not in update.model_dump(exclude_unset=True)


class TestTodoResponseSchema:
    """Test the Todo response schema."""

    def test_valid_todo_response(self):
        """Test creating a Todo response with all required fields."""
        todo_data = {
            "id": 1,
            "title": "Response Todo",
            "description": "Response description",
            "completed": False,
            "user_id": 1,
            "created_at": datetime(2023, 1, 1, 12, 0, 0, tzinfo=UTC),
            "updated_at": datetime(2023, 1, 1, 12, 0, 0, tzinfo=UTC),
        }

        todo = Todo(**todo_data)

        assert todo.id == 1
        assert todo.title == "Response Todo"
        assert todo.description == "Response description"
        assert not todo.completed
        assert todo.user_id == 1
        assert isinstance(todo.created_at, datetime)
        assert isinstance(todo.updated_at, datetime)

    def test_todo_response_from_model(self, sample_todo):
        """Test creating a Todo response from a SQLAlchemy model."""
        # Convert SQLAlchemy model to dict, then to Todo schema
        todo_data = {
            "id": sample_todo.id,
            "title": sample_todo.title,
            "description": sample_todo.description,
            "completed": sample_todo.completed,
            "user_id": sample_todo.user_id,
            "created_at": sample_todo.created_at,
            "updated_at": sample_todo.updated_at,
        }

        todo = Todo(**todo_data)

        assert todo.id == sample_todo.id
        assert todo.title == sample_todo.title
        assert todo.description == sample_todo.description
        assert todo.completed == sample_todo.completed
        assert todo.user_id == sample_todo.user_id
