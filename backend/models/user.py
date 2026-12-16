"""
User model - SQLAlchemy model for users table.
"""

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import false, func, text

from config.database import Base


class User(Base):
    """User model for authentication and authorization."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    # NULL for an account that only signs in through a social login provider
    hashed_password = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    avatar_url = Column(String, nullable=True)
    language = Column(String, default="en", nullable=False)
    # IANA timezone name (e.g. "Europe/Warsaw"), reported by the browser
    timezone = Column(String(64), nullable=True)
    email_reminders = Column(Boolean, nullable=False, server_default=false())
    # Access tokens carry this number and stop working when it moves on
    session_version = Column(Integer, nullable=False, server_default=text("0"))

    # Password reset fields
    password_reset_token = Column(String, nullable=True, index=True)
    password_reset_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Email verification fields
    email_verification_token = Column(String, nullable=True, index=True)
    email_verification_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Set when someone has proven the mailbox to this app. A verified account
    # can still be unproven if a provider vouched for the address.
    email_proven_at = Column(DateTime(timezone=True), nullable=True)

    # Account deletion by emailed link (accounts without a password)
    account_deletion_token = Column(String, nullable=True, index=True)
    account_deletion_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Set when the user finishes (or skips) the first-login onboarding
    onboarding_completed_at = Column(DateTime(timezone=True), nullable=True)

    # Set when the user finishes or skips the guided tour of the app
    tour_completed_at = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    todos = relationship("Todo", back_populates="owner", cascade="all, delete-orphan")
    categories = relationship(
        "Category", back_populates="owner", cascade="all, delete-orphan"
    )
    refresh_tokens = relationship(
        "RefreshToken", back_populates="owner", cascade="all, delete-orphan"
    )
    push_subscriptions = relationship(
        "PushSubscription", back_populates="owner", cascade="all, delete-orphan"
    )
    oauth_accounts = relationship(
        "OAuthAccount", back_populates="owner", cascade="all, delete-orphan"
    )
    api_tokens = relationship(
        "ApiToken", back_populates="owner", cascade="all, delete-orphan"
    )

    @property
    def has_password(self) -> bool:
        """Whether the account can sign in with a password."""
        return bool(self.hashed_password)

    @property
    def onboarding_completed(self) -> bool:
        """Whether the user has already gone through the onboarding."""
        return self.onboarding_completed_at is not None

    @property
    def tour_completed(self) -> bool:
        """Whether the user has already finished or skipped the guided tour."""
        return self.tour_completed_at is not None

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email})>"
