"""
Models package - SQLAlchemy models and Pydantic schemas.
"""

from models.api_token import ApiToken, ApiTokenScope
from models.category import Category, CategoryColor
from models.oauth_account import OAuthAccount
from models.push_subscription import PushSubscription
from models.refresh_token import RefreshToken
from models.schemas import (
    Category as CategorySchema,
)
from models.schemas import (
    # Category schemas
    CategoryBase,
    CategoryCreate,
    CategoryUpdate,
    LoginRequest,
    PasswordReset,
    PasswordResetRequest,
    # Todo schemas
    TodoBase,
    TodoCreate,
    TodoUpdate,
    # Auth schemas
    Token,
    TokenData,
    # User schemas
    UserBase,
    UserCreate,
    UserLanguageUpdate,
    UserResponse,
)
from models.schemas import (
    Todo as TodoSchema,
)
from models.todo import Todo
from models.user import User

__all__ = [
    # SQLAlchemy models
    "User",
    "Todo",
    "Category",
    "CategoryColor",
    "RefreshToken",
    "PushSubscription",
    "OAuthAccount",
    "ApiToken",
    "ApiTokenScope",
    # Category schemas
    "CategoryBase",
    "CategoryCreate",
    "CategoryUpdate",
    "CategorySchema",
    # Todo schemas
    "TodoBase",
    "TodoCreate",
    "TodoUpdate",
    "TodoSchema",
    # User schemas
    "UserBase",
    "UserCreate",
    "UserResponse",
    "UserLanguageUpdate",
    # Auth schemas
    "Token",
    "TokenData",
    "LoginRequest",
    "PasswordResetRequest",
    "PasswordReset",
]
