"""
Category model - SQLAlchemy model for categories table.
"""

import enum

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from config.database import Base


class CategoryColor(str, enum.Enum):
    """Predefiniowane kolory dla kategorii - spójne z paletą UI."""

    BLUE = "blue"  # #3B82F6 - Niebieski
    GREEN = "green"  # #10B981 - Zielony
    RED = "red"  # #EF4444 - Czerwony
    YELLOW = "yellow"  # #F59E0B - Żółty
    PURPLE = "purple"  # #8B5CF6 - Fioletowy
    PINK = "pink"  # #EC4899 - Różowy
    ORANGE = "orange"  # #F97316 - Pomarańczowy
    TEAL = "teal"  # #14B8A6 - Turkusowy
    INDIGO = "indigo"  # #6366F1 - Indygo
    GRAY = "gray"  # #6B7280 - Szary


class Category(Base):
    """Category model for organizing todos."""

    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    color = Column(Enum(CategoryColor), nullable=False, default=CategoryColor.BLUE)
    # Position in the user's list; deletes leave gaps until the next reorder.
    index = Column(Integer, nullable=False, default=0, server_default="0")
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # float32 text embedding (services/embedder.py); never exposed by the API
    embedding = Column(LargeBinary, nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    owner = relationship("User", back_populates="categories")
    todos = relationship("Todo", back_populates="category")

    def __repr__(self) -> str:
        return f"<Category(id={self.id}, name={self.name[:20]}...)>"
