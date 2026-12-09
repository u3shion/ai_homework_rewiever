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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LearningPlanStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class LearningPlanItemStatus(enum.StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class LearningPlanItemKind(enum.StrEnum):
    REVIEW = "review"
    PRACTICE = "practice"
    ASSESSMENT = "assessment"


class LearningPlanPriority(enum.StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LearningPlanItemSource(enum.StrEnum):
    AI = "ai"
    TEACHER = "teacher"


class LearningPlan(Base):
    __tablename__ = "learning_plans"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id", "version", name="course_student_version"),
        CheckConstraint("version >= 1", name="positive_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[LearningPlanStatus] = mapped_column(
        Enum(
            LearningPlanStatus,
            name="learning_plan_status",
            native_enum=False,
            create_constraint=True,
        ),
        default=LearningPlanStatus.DRAFT,
        server_default=LearningPlanStatus.DRAFT.name,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(100))
    model_name: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(100))
    source_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LearningPlanItem(Base):
    __tablename__ = "learning_plan_items"
    __table_args__ = (
        CheckConstraint("position >= 0", name="non_negative_position"),
        CheckConstraint("estimated_minutes >= 5", name="minimum_estimated_minutes"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_plans.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[LearningPlanItemKind] = mapped_column(
        Enum(
            LearningPlanItemKind,
            name="learning_plan_item_kind",
            native_enum=False,
            create_constraint=True,
        )
    )
    source: Mapped[LearningPlanItemSource] = mapped_column(
        Enum(
            LearningPlanItemSource,
            name="learning_plan_item_source",
            native_enum=False,
            create_constraint=True,
        )
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    expected_outcome: Mapped[str] = mapped_column(Text)
    priority: Mapped[LearningPlanPriority] = mapped_column(
        Enum(
            LearningPlanPriority,
            name="learning_plan_priority",
            native_enum=False,
            create_constraint=True,
        )
    )
    estimated_minutes: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[LearningPlanItemStatus] = mapped_column(
        Enum(
            LearningPlanItemStatus,
            name="learning_plan_item_status",
            native_enum=False,
            create_constraint=True,
        ),
        default=LearningPlanItemStatus.TODO,
        server_default=LearningPlanItemStatus.TODO.name,
        index=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
