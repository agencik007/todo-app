"""
Category routes - CRUD operations for todo categories.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from config.api_messages import ApiMessages, api_error, api_success
from config.auth import get_current_verified_user, lock_current_user, todos_reader
from config.category_catalog import CATEGORY_CATALOG
from config.database import get_db
from models.category import Category as CategoryModel
from models.category import CategoryColor
from models.schemas import (
    Category,
    CategoryCatalogItem,
    CategoryCreate,
    CategoryReorder,
    CategoryUpdate,
)
from models.user import User
from services.embedder import Embedder, embed_many, embed_one, get_loaded_embedder

router = APIRouter(prefix="/categories", tags=["categories"])

# Maximum number of categories per user
MAX_CATEGORIES_PER_USER = 50


def _next_index(db: Session, user_id: int) -> int:
    """Position after the user's last category."""
    highest = (
        db.query(func.max(CategoryModel.index))
        .filter(CategoryModel.user_id == user_id)
        .scalar()
    )
    return 0 if highest is None else highest + 1


def _categories_in_order(db: Session, user_id: int) -> list[CategoryModel]:
    return (
        db.query(CategoryModel)
        .filter(CategoryModel.user_id == user_id)
        .order_by(CategoryModel.index, CategoryModel.id)
        .all()
    )


def create_categories_for_user(
    db: Session,
    user: User,
    entries: list[tuple[str, CategoryColor]],
    embedder: Embedder | None = None,
) -> list[CategoryModel]:
    """
    Create categories for a user from (name, color) pairs.

    Skips names the user already has (case-insensitive) and stops at
    MAX_CATEGORIES_PER_USER. Does not commit; the caller owns the transaction.

    Args:
        db: Database session.
        user: Owner of the new categories.
        entries: (name, color) pairs to create, in order.
        embedder: Text embedder; categories get no embedding when it is None.

    Returns:
        list[CategoryModel]: The categories that were actually created.
    """
    names = [
        name
        for (name,) in db.query(CategoryModel.name).filter(
            CategoryModel.user_id == user.id
        )
    ]
    existing = {name.lower() for name in names}
    created: list[CategoryModel] = []
    first_index = _next_index(db, user.id)

    for name, color in entries:
        if len(names) + len(created) >= MAX_CATEGORIES_PER_USER:
            break
        if name.lower() in existing:
            continue
        created.append(
            CategoryModel(
                name=name,
                color=color,
                user_id=user.id,
                index=first_index + len(created),
            )
        )
        existing.add(name.lower())

    # One model call for all the names instead of one per category.
    vectors = embed_many(embedder, [category.name for category in created])
    for category, vector in zip(created, vectors, strict=True):
        category.embedding = vector
        db.add(category)

    db.flush()
    return created


@router.get("", response_model=list[Category])
def get_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_reader),
) -> list[Category]:
    """
    Get all categories for the current user.

    Args:
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        List[Category]: The user's categories, in their order.
    """
    return _categories_in_order(db, current_user.id)


@router.get("/catalog", response_model=list[CategoryCatalogItem])
def get_category_catalog(
    current_user: User = Depends(get_current_verified_user),
) -> list[CategoryCatalogItem]:
    """
    Get the starter category catalogue, with names in the user's language.

    Args:
        current_user: Current authenticated user.

    Returns:
        List[CategoryCatalogItem]: Catalogue entries in display order.
    """
    return [
        CategoryCatalogItem(
            key=entry.key,
            icon=entry.icon,
            color=entry.color,
            name=entry.name(current_user.language),
            preselected=entry.preselected,
        )
        for entry in CATEGORY_CATALOG
    ]


@router.get("/{categoryId}", response_model=Category)
def read_category(
    categoryId: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(todos_reader),
) -> Category:
    """
    Get a specific category by ID.

    Args:
        categoryId: ID of the category to retrieve.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        Category: The requested category.

    Raises:
        HTTPException: If category not found or user doesn't have access.
    """
    category = db.query(CategoryModel).filter(CategoryModel.id == categoryId).first()

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' category IDs.
    if category.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    return category


@router.post("", response_model=Category, status_code=status.HTTP_201_CREATED)
def create_category(
    category: CategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_verified_user),
    embedder: Embedder | None = Depends(get_loaded_embedder),
) -> Category:
    """
    Create a new category.

    Args:
        category: Category data to create.
        db: Database session.
        current_user: Current authenticated user.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        Category: The created category.

    Raises:
        HTTPException: If user has reached the maximum number of categories.
    """
    current_user = lock_current_user(db, current_user)
    category_count = (
        db.query(func.count(CategoryModel.id))
        .filter(CategoryModel.user_id == current_user.id)
        .scalar()
    )

    if category_count >= MAX_CATEGORIES_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=api_error(ApiMessages.CATEGORY_LIMIT_REACHED),
        )

    # Create new category
    category_data = category.model_dump()
    category_data["user_id"] = current_user.id
    category_data["embedding"] = embed_one(embedder, category.name)
    category_data["index"] = _next_index(db, current_user.id)

    db_category = CategoryModel(**category_data)
    db.add(db_category)
    db.commit()
    db.refresh(db_category)

    return db_category


@router.put("/{categoryId}", response_model=Category)
def update_category(
    categoryId: int,
    category_update: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_verified_user),
    embedder: Embedder | None = Depends(get_loaded_embedder),
) -> Category:
    """
    Update an existing category.

    Args:
        categoryId: ID of the category to update.
        category_update: Updated category data.
        db: Database session.
        current_user: Current authenticated user.
        embedder: Text embedder, or None when AI suggestions are unavailable.

    Returns:
        Category: The updated category.

    Raises:
        HTTPException: If category not found or user is not the owner.
    """
    category = db.query(CategoryModel).filter(CategoryModel.id == categoryId).first()

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' category IDs.
    if category.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    # Update only provided fields
    update_data = category_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)

    if "name" in update_data:
        category.embedding = embed_one(embedder, category.name)

    db.commit()
    db.refresh(category)
    return category


@router.patch("/{categoryId}/reorder", response_model=list[Category])
def reorder_category(
    categoryId: int,
    reorder_data: CategoryReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_verified_user),
) -> list[Category]:
    """
    Move a category to another position and renumber the user's list.

    Args:
        categoryId: ID of the category to move.
        reorder_data: The new position; past the end means last.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        List[Category]: All the user's categories in their new order.

    Raises:
        HTTPException: If category not found or user is not the owner.
    """
    current_user = lock_current_user(db, current_user)
    categories = _categories_in_order(db, current_user.id)
    moved = next((c for c in categories if c.id == categoryId), None)

    # Someone else's category is not in the list, so it is a 404 like a
    # missing one and IDs can't be enumerated.
    if moved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    categories.remove(moved)
    categories.insert(reorder_data.index, moved)
    for position, category in enumerate(categories):
        category.index = position
    db.commit()

    return _categories_in_order(db, current_user.id)


@router.delete("/{categoryId}")
def delete_category(
    categoryId: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_verified_user),
) -> dict:
    """
    Delete a category.

    Note: Todos associated with this category will have their category_id set to NULL.

    Args:
        categoryId: ID of the category to delete.
        db: Database session.
        current_user: Current authenticated user.

    Returns:
        dict: Success message.

    Raises:
        HTTPException: If category not found or user is not the owner.
    """
    category = db.query(CategoryModel).filter(CategoryModel.id == categoryId).first()

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    # Both "doesn't exist" and "belongs to someone else" return 404, so the
    # response can't be used to enumerate other users' category IDs.
    if category.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=api_error(ApiMessages.CATEGORY_NOT_FOUND),
        )

    db.delete(category)
    db.commit()
    return api_success(ApiMessages.CATEGORY_DELETED_SUCCESS)
