"""
Todo routes - CRUD operations for todo items.
"""

from datetime import UTC, date, datetime, time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from slowapi.util import get_remote_address
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import lock_current_user, todos_reader, todos_writer
from config.database import get_db
from config.rate_limit import create_limiter
from models.category import Category as CategoryModel
from models.schemas import (
    CategorySuggestion,
    CategorySuggestionRequest,
    Todo,
    TodoCreate,
    TodoUpdate,
)
from models.todo import Todo as TodoModel
from models.user import User
from services.api_tokens import is_api_token
from services.auth_service import hash_one_time_token, verify_token
from services.completion import resolve_completed_at
from services.embedder import (
    Embedder,
    embed_one,
    get_embedder,
    get_loaded_embedder,
    todo_embedding_text,
)
from services.reminders import ReminderError, apply_reminder, resolve_reminder
from services.suggestion_service import SuggestionsUnavailableError, suggest_category

router = APIRouter(prefix="/todos", tags=["todos"])


def suggestion_rate_limit_key(request: Request) -> str:
    """Rate-limit per user (id from the Bearer access token), per API token,
    else per IP."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and is_api_token(token):
        return f"api-token:{hash_one_time_token(token)}"
    if scheme.lower() == "bearer" and token:
        payload = verify_token(token, token_type="access")
        if payload and payload.get("sub"):
            return f"user:{payload['sub']}"
    return get_remote_address(request)


limiter = create_limiter(suggestion_rate_limit_key)


def validate_due(due_date: date | None, due_time: time | None) -> None:
    """
    Validate that a due time comes with a due date.

    Args:
        due_date: Due date of the todo, if any.
        due_time: Due time of the todo, if any.

    Raises:
        HTTPException: 422 if a time is set without a date.
    """
    if due_time is not None and due_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=api_error(ApiMessages.TODO_DUE_TIME_WITHOUT_DATE),
        )


def resolve_due(todo: TodoModel, update_data: dict) -> tuple[date | None, time | None]:
    """
    Work out the due date and time a todo ends up with after an update.

    An explicit null due date without a due time in the body clears both.

    Args:
        todo: The stored todo.
        update_data: Fields sent in the update (unset fields excluded).

    Returns:
        tuple: The final (due_date, due_time) pair.
    """
    due_date = update_data.get("due_date", todo.due_date)
    if "due_time" in update_data:
        due_time = update_data["due_time"]
    elif due_date is None:
        due_time = None
    else:
        due_time = todo.due_time
    return due_date, due_time


def validate_reminder(
    due_date: date | None, due_time: time | None, offset: int | None
) -> int | None:
    """
    Validate a reminder against the final due pair.

    Args:
        due_date: Final due date of the todo.
        due_time: Final due time of the todo.
        offset: Requested reminder offset, if any.

    Returns:
        int | None: The normalized offset to store.

    Raises:
        HTTPException: 422 if the reminder has no date or an unavailable offset.
    """
    try:
        return resolve_reminder(due_date, due_time, offset)
    except ReminderError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=api_error(error.message),
        ) from None


def validate_category_ownership(
    db: Session, category_id: int | None, user_id: int
) -> None:
    """
    Validate that the category belongs to the user.

    Args:
        db: Database session.
        category_id: ID of the category to validate.
        user_id: ID of the user who should own the category.

    Raises:
        HTTPException: If category not found or doesn't belong to user.
    """
    if category_id is None:
        return

    category = db.query(CategoryModel).filter(CategoryModel.id == category_id).first()
    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' category IDs.
    if category is None or category.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )


def find_todo_by_client_id(
    db: Session, user_id: int, client_id: UUID
) -> TodoModel | None:
    """Return the user's todo created with the given client_id, if any."""
    return (
        db.query(TodoModel)
        .filter(TodoModel.user_id == user_id, TodoModel.client_id == str(client_id))
        .first()
    )


@router.get("", response_model=list[Todo])
def get_todos(
    skip: int = Query(0, ge=0),
    limit: int | None = Query(None, ge=0),
    categoryId: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_reader),
) -> list[Todo]:
    """
    Get all todos for current user.

    Args:
        skip: Number of records to skip (pagination).
        limit: Maximum number of records to return; all of them by default.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        List[Todo]: List of todo items.
    """
    # Filtered by the current user's own id, so the owner is always
    # current_user - no need to join User just to look up its own email.
    query = (
        db.query(TodoModel)
        .options(selectinload(TodoModel.category))
        .filter(TodoModel.user_id == current_user.id)
    )

    # Filter by category_id if provided
    if categoryId is not None:
        query = query.filter(TodoModel.category_id == categoryId)

    todos = query.order_by(TodoModel.index.asc()).offset(skip).limit(limit).all()

    for todo in todos:
        todo.owner_email = current_user.email

    return todos


@router.post("/suggest-category", response_model=CategorySuggestion)
@limiter.limit("60/minute")
def suggest_category_for_todo(
    request: Request,
    suggestion_request: CategorySuggestionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_reader),
    embedder: Embedder | None = Depends(get_embedder),
) -> CategorySuggestion:
    """
    Suggest a category for a todo being written, using the local embedding model.

    A sync route on purpose: inference runs in the threadpool, off the event
    loop.

    Args:
        request: FastAPI request object (for rate limiting).
        suggestion_request: Title and description typed so far.
        db: Database session.
        current_user: Current authenticated user.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        CategorySuggestion: One of the user's categories, a catalogue category to
        create, or no suggestion.

    Raises:
        HTTPException: 503 if suggestions are disabled or the model fails.
    """
    unavailable = HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=api_error(ApiMessages.SUGGESTIONS_UNAVAILABLE),
    )
    if embedder is None:
        raise unavailable
    try:
        return suggest_category(
            db,
            current_user,
            embedder,
            suggestion_request.title,
            suggestion_request.description,
        )
    except SuggestionsUnavailableError:
        raise unavailable from None


@router.get("/{todoId}", response_model=Todo)
def read_todo(
    todoId: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_reader),
) -> Todo:
    """
    Get a specific todo by ID.

    Args:
        todoId: ID of the todo to retrieve.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        Todo: The requested todo item.

    Raises:
        HTTPException: If todo not found or user doesn't have access.
    """
    todo = (
        db.query(TodoModel)
        .options(selectinload(TodoModel.category))
        .filter(TodoModel.id == todoId)
        .first()
    )

    if todo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' todo IDs.
    if todo.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    todo.owner_email = current_user.email
    return todo


@router.post("", response_model=Todo, status_code=status.HTTP_201_CREATED)
def create_todo(
    todo: TodoCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_writer),
    embedder: Embedder | None = Depends(get_loaded_embedder),
) -> Todo:
    """
    Create a new todo.

    Idempotent per client_id: the client retries a create it made offline
    until it gets an answer, so a repeated client_id returns the todo created
    the first time (200) instead of a duplicate (201).

    Args:
        todo: Todo data to create.
        response: Used to answer a repeated create with 200.
        db: Database session.
        current_user: Current authenticated user.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        Todo: The created (or previously created) todo item.
    """
    current_user = lock_current_user(db, current_user)
    if todo.client_id is not None:
        existing = find_todo_by_client_id(db, current_user.id, todo.client_id)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            existing.owner_email = current_user.email
            return existing

    validate_due(todo.due_date, todo.due_time)

    todo_data = todo.model_dump()
    todo_data["reminder_offset_minutes"] = validate_reminder(
        todo.due_date, todo.due_time, todo.reminder_offset_minutes
    )
    todo_data["completed_at"] = resolve_completed_at(
        was_completed=False,
        completed=todo.completed,
        current=None,
        requested=todo.completed_at,
        now=datetime.now(UTC),
    )
    todo_data["user_id"] = current_user.id
    if todo.client_id is not None:
        todo_data["client_id"] = str(todo.client_id)

    # Validate category ownership if category_id provided
    validate_category_ownership(db, todo_data.get("category_id"), current_user.id)

    max_index = (
        db.query(func.max(TodoModel.index))
        .filter(TodoModel.user_id == current_user.id)
        .scalar()
    )
    max_index = max_index if max_index is not None else -1
    todo_data["index"] = max_index + 1
    todo_data["embedding"] = embed_one(
        embedder, todo_embedding_text(todo.title, todo.description)
    )

    db_todo = TodoModel(**todo_data)
    apply_reminder(db_todo, current_user.timezone)
    db.add(db_todo)
    try:
        db.commit()
    except IntegrityError:
        # The same client_id arrived twice at once and the other request won.
        db.rollback()
        if todo.client_id is None:
            raise
        existing = find_todo_by_client_id(db, current_user.id, todo.client_id)
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        existing.owner_email = current_user.email
        return existing
    db.refresh(db_todo)

    db_todo.owner_email = current_user.email
    return db_todo


@router.put("/{todoId}", response_model=Todo)
def update_todo(
    todoId: int,
    todo_update: TodoUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_writer),
    embedder: Embedder | None = Depends(get_loaded_embedder),
) -> Todo:
    """
    Update an existing todo.

    Args:
        todoId: ID of the todo to update.
        todo_update: Updated todo data.
        db: Database session.
        current_user: Current authenticated user.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        Todo: The updated todo item.

    Raises:
        HTTPException: If todo not found or user is not the owner.
    """
    update_data = todo_update.model_dump(exclude_unset=True)
    recompute_reminder = bool(
        {"due_date", "due_time", "reminder_offset_minutes"} & update_data.keys()
    )
    if recompute_reminder:
        current_user = lock_current_user(db, current_user)

    todo = db.query(TodoModel).filter(TodoModel.id == todoId).first()

    if todo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' todo IDs.
    if todo.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    # Validate category ownership if category_id is being updated
    if "category_id" in update_data:
        validate_category_ownership(db, update_data.get("category_id"), current_user.id)

    # Validate the final due pair before touching the todo
    if "due_date" in update_data or "due_time" in update_data:
        due_date, due_time = resolve_due(todo, update_data)
        validate_due(due_date, due_time)
        update_data["due_date"], update_data["due_time"] = due_date, due_time

    # Validate the final reminder too; clearing the due date clears it.
    if recompute_reminder:
        final_date = update_data.get("due_date", todo.due_date)
        final_time = update_data.get("due_time", todo.due_time)
        if "reminder_offset_minutes" in update_data:
            offset = update_data["reminder_offset_minutes"]
        elif final_date is None:
            offset = None
        else:
            offset = todo.reminder_offset_minutes
        update_data["reminder_offset_minutes"] = validate_reminder(
            final_date, final_time, offset
        )

    # The completion time is only read together with the completed flag, and
    # resolved before that flag overwrites the stored one.
    requested_completed_at = update_data.pop("completed_at", None)
    if update_data.get("completed") is not None:
        todo.completed_at = resolve_completed_at(
            was_completed=bool(todo.completed),
            completed=update_data["completed"],
            current=todo.completed_at,
            requested=requested_completed_at,
            now=datetime.now(UTC),
        )

    for field, value in update_data.items():
        setattr(todo, field, value)

    if recompute_reminder:
        apply_reminder(todo, current_user.timezone)

    if "title" in update_data or "description" in update_data:
        todo.embedding = embed_one(
            embedder, todo_embedding_text(todo.title, todo.description)
        )

    db.commit()
    db.refresh(todo)
    todo.owner_email = current_user.email
    return todo


@router.delete("/{todoId}")
def delete_todo(
    todoId: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_writer),
) -> dict:
    """
    Delete a todo.

    Args:
        todoId: ID of the todo to delete.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: If todo not found or user is not the owner.
    """
    todo = db.query(TodoModel).filter(TodoModel.id == todoId).first()

    if todo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' todo IDs.
    if todo.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    db.delete(todo)
    db.commit()
    return api_success(ApiMessages.TODO_DELETED_SUCCESS)


@router.patch("/{todoId}/reorder", response_model=Todo)
def reorder_todo(
    todoId: int,
    reorder_data: TodoUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_writer),
) -> Todo:
    """
    Update the index of a todo for drag-and-drop reordering.

    Args:
        todoId: ID of the todo to reorder.
        reorder_data: Contains the new index.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        Todo: The reordered todo item.

    Raises:
        HTTPException: If todo not found, user is not owner, or invalid index.
    """
    if "index" not in reorder_data.model_fields_set:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.TODO_INVALID_INDEX),
        )

    todo = db.query(TodoModel).filter(TodoModel.id == todoId).first()

    if todo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' todo IDs.
    if todo.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.TODO_NOT_FOUND),
        )

    old_index = todo.index
    new_index = reorder_data.index

    if old_index != new_index:
        if old_index < new_index:
            # Moving down: shift items between old and new index up (decrement index)
            db.query(TodoModel).filter(
                TodoModel.user_id == current_user.id,
                TodoModel.index > old_index,
                TodoModel.index <= new_index,
            ).update({TodoModel.index: TodoModel.index - 1}, synchronize_session=False)
        else:
            # Moving up: shift items between new and old index down (increment index)
            db.query(TodoModel).filter(
                TodoModel.user_id == current_user.id,
                TodoModel.index >= new_index,
                TodoModel.index < old_index,
            ).update({TodoModel.index: TodoModel.index + 1}, synchronize_session=False)

        todo.index = new_index
        db.commit()

    db.refresh(todo)

    # We might want to re-fetch email if needed, but for simplicity:
    todo.owner_email = current_user.email
    return todo
