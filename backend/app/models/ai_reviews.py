import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.assignments import ReviewCommentKind


class AIReviewStatus(enum.StrEnum):
    DRAFT = "draft"
    APPLIED = "applied"


class AIReviewDraft(Base):
    __tablename__ = "ai_review_drafts"
    __table_args__ = (
        CheckConstraint(
            "suggested_total_score IS NULL OR suggested_total_score >= 0",
            name="non_negative_suggested_total_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), unique=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(100))
    model_name: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(100))
    status: Mapped[AIReviewStatus] = mapped_column(
        Enum(
            AIReviewStatus,
            name="ai_review_status",
            native_enum=False,
            create_constraint=True,
        ),
        default=AIReviewStatus.DRAFT,
        server_default=AIReviewStatus.DRAFT.name,
        index=True,
    )
    suggested_total_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    summary: Mapped[str] = mapped_column(Text)
    strengths: Mapped[list[str]] = mapped_column(JSON, default=list)
    recommendations: Mapped[list[str]] = mapped_column(JSON, default=list)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    applied_review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reviews.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AIReviewCriterionAssessment(Base):
    __tablename__ = "ai_review_criterion_assessments"
    __table_args__ = (
        CheckConstraint(
            "suggested_score IS NULL OR suggested_score >= 0",
            name="non_negative_suggested_score",
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="valid_confidence"),
    )

    ai_review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_review_drafts.id", ondelete="CASCADE"), primary_key=True
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rubric_criteria.id", ondelete="RESTRICT"), primary_key=True
    )
    suggested_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    confidence: Mapped[float] = mapped_column(Float)
    rationale: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list[str]] = mapped_column(JSON, default=list)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class AIReviewFinding(Base):
    __tablename__ = "ai_review_findings"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="valid_confidence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    ai_review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_review_drafts.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assignment_items.id", ondelete="SET NULL"), index=True
    )
    answer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("submission_answers.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[ReviewCommentKind] = mapped_column(
        Enum(
            ReviewCommentKind,
            name="ai_review_finding_kind",
            native_enum=False,
            create_constraint=True,
        )
    )
    body: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
