"""
ApiToken model - personal access tokens for scripts and integrations.
"""

import enum

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from config.database import Base


class ApiTokenScope(str, enum.Enum):
    """What an API token may do."""

    TODOS_READ = "todos:read"
    TODOS_WRITE = "todos:write"


class ApiToken(Base):
    """
    A long-lived token a user creates for a script or an integration (e.g. an
    MCP server), sent as ``Authorization: Bearer <token>``.

    Only the SHA-256 hash of the token is stored; the raw value is shown once,
    when the token is created. A token works only on the routes that accept
    one of its scopes, and only while the user's ``session_version`` is the
    one it was created under: a password reset, the first proof of the mailbox
    or a stolen refresh token end it together with every session.
    """

    __tablename__ = "api_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(50), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    # The start of the raw token, so the user can tell their tokens apart
    token_prefix = Column(String(16), nullable=False)
    scopes = Column(ARRAY(String(32)), nullable=False)
    session_version = Column(Integer, nullable=False)
    # NULL: the token never expires
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    owner = relationship("User", back_populates="api_tokens")

    def __repr__(self) -> str:
        return f"<ApiToken(id={self.id}, user_id={self.user_id})>"
