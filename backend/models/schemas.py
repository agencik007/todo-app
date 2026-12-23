"""
Pydantic schemas - Request/Response models for API validation.
"""

from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    MISSING,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    UrlConstraints,
    field_validator,
)
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError, Url

from config.oauth import OAuthProvider
from models.api_token import ApiTokenScope
from models.category import CategoryColor
from services.push_endpoints import is_allowed_push_endpoint


class CamelBaseModel(BaseModel):
    """Base model with camelCase serialization."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# =============================================================================
# Category Schemas
# =============================================================================


class CategoryBase(CamelBaseModel):
    """Base schema for categories."""

    name: str = Field(..., min_length=1, max_length=50, description="Category name")
    color: CategoryColor = CategoryColor.BLUE


class CategoryCreate(CategoryBase):
    """Schema for creating a new category."""


class CategoryUpdate(CamelBaseModel):
    """Schema for updating a category."""

    name: str | MISSING = Field(MISSING, min_length=1, max_length=50)
    color: CategoryColor | MISSING = MISSING


class CategoryReorder(CamelBaseModel):
    """Schema for moving a category in the user's list."""

    index: int = Field(ge=0, description="New position, counted from 0")


class Category(CategoryBase):
    """Schema for category API responses."""

    # model_config = ConfigDict(from_attributes=True)  # Inherited from CamelBaseModel

    id: int
    index: int
    user_id: int
    created_at: datetime
    updated_at: datetime


class CategoryCatalogItem(CamelBaseModel):
    """Schema for a starter category catalogue entry, localised for the user."""

    key: str
    icon: str
    color: CategoryColor
    name: str
    preselected: bool


# =============================================================================
# Todo Schemas
# =============================================================================


class TodoBase(CamelBaseModel):
    """Base schema for todo items."""

    title: str = Field(..., min_length=1, description="Title must not be empty")
    description: str | None = None
    completed: bool = False
    index: int = 0
    category_id: int | None = None
    due_date: date | None = None
    due_time: time | None = None
    reminder_offset_minutes: int | None = None


def normalize_due_time(v: time | None) -> time | None:
    """Keep a due time at minute precision and refuse a UTC offset."""
    if v is None:
        return None
    if v.tzinfo is not None:
        raise PydanticCustomError(
            "due_time_offset", "Due time must not carry a UTC offset"
        )
    return v.replace(second=0, microsecond=0)


COMPLETED_AT_DESCRIPTION = (
    "When the todo was completed (with a UTC offset). Only read together with "
    "completed; a time in the future or before 2000 is replaced with the server "
    "time."
)


class TodoCreate(TodoBase):
    """Schema for creating a new todo."""

    client_id: UUID | None = Field(
        default=None,
        description=(
            "Client-generated id. Repeating a create with the same client_id "
            "returns the existing todo instead of creating a duplicate "
            "(offline changes are retried until they get through)."
        ),
    )
    completed_at: AwareDatetime | None = Field(
        default=None, description=COMPLETED_AT_DESCRIPTION
    )

    _normalize_due_time = field_validator("due_time")(normalize_due_time)


class TodoUpdate(CamelBaseModel):
    """Schema for updating an existing todo (all fields optional)."""

    title: str | MISSING = Field(MISSING, min_length=1)
    description: str | None = None
    completed: bool | MISSING = MISSING
    completed_at: AwareDatetime | None = Field(
        default=None, description=COMPLETED_AT_DESCRIPTION
    )
    index: int | MISSING = MISSING
    category_id: int | None = None
    due_date: date | None = None
    due_time: time | None = None
    reminder_offset_minutes: int | None = None

    _normalize_due_time = field_validator("due_time")(normalize_due_time)


class Todo(TodoBase):
    """Schema for todo API responses (includes id and timestamps)."""

    # model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    client_id: UUID | None = None
    owner_email: str | None = None
    completed_at: datetime | None = None
    remind_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    category: Category | None = None


class CategorySuggestionRequest(CamelBaseModel):
    """Text of a todo being written, to suggest a category for."""

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=1000)


class SuggestedNewCategory(CamelBaseModel):
    """A catalogue category the user doesn't have yet, named in their language."""

    key: str
    name: str
    color: CategoryColor


class CategorySuggestion(CamelBaseModel):
    """
    Suggested category for a new todo.

    Either category_id (one of the user's categories) or new_category (a catalogue category
    to create) is set, or neither ("no suggestion", confidence "low"). reason is
    the title of the most similar past todo, or None when the category name matched.
    """

    category_id: int | None = None
    new_category: SuggestedNewCategory | None = None
    confidence: Literal["high", "medium", "low"]
    reason: str | None = None


# =============================================================================
# User Schemas
# =============================================================================


class UserBase(CamelBaseModel):
    """Base schema for users."""

    email: EmailStr


class UserCreate(UserBase):
    """Schema for user registration."""

    password: str = Field(
        ..., min_length=8, description="Password must be at least 8 characters"
    )
    language: str = Field(
        "en",
        pattern="^(en|pl)$",
        description="Interface language at sign-up; used for the account's emails",
    )

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        from config.password_validator import validate_password_strength

        return validate_password_strength(v)


class UserResponse(UserBase):
    """Schema for user API responses."""

    # model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    is_verified: bool
    avatar_url: str | None = None
    language: str
    timezone: str | None = None
    email_reminders: bool = False
    onboarding_completed: bool = False
    tour_completed: bool = False
    has_password: bool = True
    message: str | None = None
    created_at: datetime
    updated_at: datetime


class OnboardingRequest(CamelBaseModel):
    """Schema for finishing the first-login onboarding with starter categories."""

    category_keys: list[str] = Field(default_factory=list, max_length=15)

    @field_validator("category_keys")
    @classmethod
    def check_known_keys(cls, v: list[str]) -> list[str]:
        from config.category_catalog import get_catalog_entry

        for key in v:
            if get_catalog_entry(key) is None:
                # PydanticCustomError keeps the error context JSON-serializable,
                # which the 422 handler in main.py relies on.
                raise PydanticCustomError(
                    "unknown_category_key", "Unknown category key: {key}", {"key": key}
                )
        return v


class UserLanguageUpdate(CamelBaseModel):
    """Schema for updating user language."""

    language: str = Field(..., pattern="^(en|pl)$")


class TimezoneUpdate(CamelBaseModel):
    """Schema for updating the user's IANA timezone."""

    timezone: str = Field(..., max_length=64)


class EmailRemindersUpdate(CamelBaseModel):
    """Schema for switching email reminders on or off."""

    enabled: bool


class UserDeleteConfirm(CamelBaseModel):
    """Schema for confirming account deletion with the current password."""

    password: str = Field(..., min_length=1)


class AccountDeletionConfirm(CamelBaseModel):
    """Schema for confirming account deletion with the emailed token."""

    token: str = Field(..., min_length=1)


class Connection(CamelBaseModel):
    """A provider identity linked to the account."""

    provider: OAuthProvider
    # The provider's address, shown so the user knows which account it is
    email: str
    created_at: datetime


class ConnectionsResponse(CamelBaseModel):
    """The ways to sign in to the account besides the current session."""

    has_password: bool
    email_proven: bool
    connections: list[Connection]


# =============================================================================
# Authentication Schemas
# =============================================================================


class Token(CamelBaseModel):
    """Schema for JWT token response."""

    access_token: str
    token_type: str = "bearer"
    message: str | None = None


class TokenData(CamelBaseModel):
    """Schema for decoded token data."""

    user_id: int | None = None
    email: str | None = None


class LoginRequest(CamelBaseModel):
    """Schema for JSON login request."""

    email: EmailStr
    password: str


class ProvidersResponse(CamelBaseModel):
    """Social login providers the server is configured for."""

    providers: list[OAuthProvider]


class ConnectResponse(CamelBaseModel):
    """Where to send the browser to connect a provider."""

    authorization_url: str


# =============================================================================
# Password Reset Schemas
# =============================================================================


class PasswordResetRequest(CamelBaseModel):
    """Schema for password reset request (forgot password)."""

    email: EmailStr


class PasswordReset(CamelBaseModel):
    """Schema for password reset with token."""

    token: str
    new_password: str = Field(
        ..., min_length=8, description="Password must be at least 8 characters"
    )

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        from config.password_validator import validate_password_strength

        return validate_password_strength(v)


class PasswordResetResponse(CamelBaseModel):
    """Result of a password reset."""

    message: str
    # Providers disconnected because this was the first proof of the mailbox
    removed_providers: list[OAuthProvider] = []


# =============================================================================
# Push Schemas
# =============================================================================


class PushConfig(CamelBaseModel):
    """Whether web push is set up and the public VAPID key browsers subscribe with."""

    enabled: bool
    public_key: str | None = None


# Browsers hand out https endpoints only; the cap bounds the stored value.
HttpsUrl = Annotated[Url, UrlConstraints(allowed_schemes=["https"], max_length=2048)]


class PushKeys(CamelBaseModel):
    """Encryption keys of a browser's push subscription."""

    p256dh: str = Field(..., min_length=1, max_length=255)
    auth: str = Field(..., min_length=1, max_length=255)


class PushSubscriptionCreate(CamelBaseModel):
    """A browser's push subscription (https endpoints only)."""

    endpoint: HttpsUrl
    keys: PushKeys
    user_agent: str | None = Field(default=None, max_length=1000)

    @field_validator("endpoint")
    @classmethod
    def endpoint_on_known_push_service(cls, v: Url) -> Url:
        if not is_allowed_push_endpoint(str(v)):
            raise PydanticCustomError(
                "push_endpoint_not_allowed", "PUSH_ENDPOINT_NOT_ALLOWED"
            )
        return v


class PushSubscriptionDelete(CamelBaseModel):
    """Identifies the subscription to remove."""

    endpoint: HttpsUrl


class PushResult(CamelBaseModel):
    """Result of a push endpoint: an API message code."""

    message: str


# =============================================================================
# API Token Schemas
# =============================================================================


class ApiTokenCreate(CamelBaseModel):
    """A new API token for a script or an integration."""

    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
    ]
    scopes: list[ApiTokenScope] = Field(min_length=1)
    expires_in_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Lifetime in days; null for a token that never expires",
    )

    @field_validator("scopes")
    @classmethod
    def unique_scopes(cls, v: list[ApiTokenScope]) -> list[ApiTokenScope]:
        return list(dict.fromkeys(v))


class ApiToken(CamelBaseModel):
    """An API token as listed to its owner (never the token itself)."""

    id: int
    name: str
    token_prefix: str = Field(description="Start of the token, to tell it apart")
    scopes: list[ApiTokenScope]
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class ApiTokenCreated(ApiToken):
    """A token just created: the only response that carries its value."""

    token: str = Field(description="The token; it is not shown again")
    message: str | None = None
