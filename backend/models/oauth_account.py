"""
OAuthAccount model - SQLAlchemy model for linked social login identities.
"""

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from config.database import Base
from config.oauth import OAuthProvider


class OAuthAccount(Base):
    """
    A provider identity that can sign in to a user's account.

    The identity is (provider, subject), never the email: that one is the
    provider's address, kept only to show which account is connected.
    """

    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint(
            "provider", "subject", name="uq_oauth_accounts_provider_subject"
        ),
        UniqueConstraint("user_id", "provider", name="uq_oauth_accounts_user_provider"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider = Column(Enum(OAuthProvider, name="oauthprovider"), nullable=False)
    subject = Column(String(255), nullable=False)
    email = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User", back_populates="oauth_accounts")

    def __repr__(self) -> str:
        return (
            f"<OAuthAccount(id={self.id}, user_id={self.user_id}, "
            f"provider={self.provider})>"
        )
