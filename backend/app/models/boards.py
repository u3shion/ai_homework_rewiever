import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BoardStatus(enum.StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class BoardScope(enum.StrEnum):
    SHARED = "shared"
    PERSONAL = "personal"


class Board(Base):
    __tablename__ = "boards"
    __table_args__ = (
        CheckConstraint(
            "(scope = 'SHARED' AND course_id IS NOT NULL) OR "
            "(scope = 'PERSONAL' AND course_id IS NULL)",
            name="scope_course_consistency",
        ),
        CheckConstraint("state_version >= 1", name="positive_state_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), index=True)
    scope: Mapped[BoardScope] = mapped_column(
        Enum(
            BoardScope,
            name="board_scope",
            native_enum=False,
            create_constraint=True,
        ),
        default=BoardScope.SHARED,
        server_default=BoardScope.SHARED.name,
        index=True,
    )
    status: Mapped[BoardStatus] = mapped_column(
        Enum(
            BoardStatus,
            name="board_status",
            native_enum=False,
            create_constraint=True,
        ),
        default=BoardStatus.ACTIVE,
        server_default=BoardStatus.ACTIVE.name,
        index=True,
    )
    state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BoardStudent(Base):
    __tablename__ = "board_students"

    board_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class BoardRevision(Base):
    __tablename__ = "board_revisions"
    __table_args__ = (
        UniqueConstraint("board_id", "version", name="board_version"),
        CheckConstraint("version >= 1", name="positive_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    board_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    saved_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
