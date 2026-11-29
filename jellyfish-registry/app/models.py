"""SQLAlchemy models for Jellyfish Registry."""
import enum
from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    Index,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    jellyfish_name: Mapped[str] = mapped_column(String(100), default="Aurelia", nullable=False)
    is_founder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    founder_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_login: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    last_sync: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    refresh_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    jellyfish_state: Mapped[Optional["JellyfishState"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    sync_logs: Mapped[List["SyncLog"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email}, jellyfish={self.jellyfish_name})>"


class JellyfishState(Base):
    __tablename__ = "jellyfish_states"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    mood: Mapped[str] = mapped_column(String(50), default="calm", nullable=False)
    tap_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    equipped: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    decision_history: Mapped[List[dict]] = mapped_column(JSONB, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="jellyfish_state")

    def __repr__(self) -> str:
        return f"<JellyfishState(user_id={self.user_id}, mood={self.mood}, taps={self.tap_count})>"


class SyncLog(Base):
    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # "push" | "pull"
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="sync_logs")

    def __repr__(self) -> str:
        return f"<SyncLog(id={self.id}, user_id={self.user_id}, direction={self.direction})>"


# Indexes
Index("ix_sync_logs_user_created", SyncLog.user_id, SyncLog.created_at)
Index("ix_users_founder", User.is_founder, User.id)