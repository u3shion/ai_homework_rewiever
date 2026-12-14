import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.assignments import (
    AssignmentItemType,
    AssignmentStatus,
    RecipientStatus,
    ReviewCommentKind,
    ReviewCommentSource,
    ReviewCommentStatus,
    ReviewStatus,
    SubmissionStatus,
)
from app.schemas.academic import TopicRead
from app.schemas.user import UserRead


class AssignmentCreate(BaseModel):
    course_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    instructions: str | None = Field(default=None, max_length=20_000)
    due_at: datetime | None = None
    max_score: Decimal = Field(default=Decimal("0"), ge=0, max_digits=8, decimal_places=2)
    max_attempts: int = Field(default=1, ge=1, le=20)
    topic_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_due_at(self) -> "AssignmentCreate":
        if self.due_at is not None and self.due_at.tzinfo is None:
            raise ValueError("due_at must include a timezone")
        if len(set(self.topic_ids)) != len(self.topic_ids):
            raise ValueError("topic_ids must be unique")
        return self


class AssignmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    instructions: str | None = Field(default=None, max_length=20_000)
    due_at: datetime | None = None
    max_score: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    max_attempts: int | None = Field(default=None, ge=1, le=20)


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    created_by_id: uuid.UUID
    target_student_id: uuid.UUID | None
    source_learning_plan_item_id: uuid.UUID | None
    title: str
    description: str | None
    instructions: str | None
    status: AssignmentStatus
    due_at: datetime | None
    max_score: Decimal
    max_attempts: int
    published_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AssignmentListItem(AssignmentRead):
    course_title: str


class AssignmentItemCreate(BaseModel):
    item_type: AssignmentItemType
    title: str = Field(min_length=1, max_length=250)
    prompt: str = Field(min_length=1, max_length=30_000)
    position: int = Field(default=0, ge=0, le=10_000)
    max_score: Decimal = Field(default=Decimal("0"), ge=0, max_digits=8, decimal_places=2)
    config: dict[str, Any] = Field(default_factory=dict)
    reference_answer: dict[str, Any] | None = None


class AssignmentItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    prompt: str | None = Field(default=None, min_length=1, max_length=30_000)
    position: int | None = Field(default=None, ge=0, le=10_000)
    max_score: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    config: dict[str, Any] | None = None
    reference_answer: dict[str, Any] | None = None


class AssignmentItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assignment_id: uuid.UUID
    item_type: AssignmentItemType
    title: str
    prompt: str
    position: int
    max_score: Decimal
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class AssignmentItemAuthorRead(AssignmentItemRead):
    reference_answer: dict[str, Any] | None


class CriterionCreate(BaseModel):
    item_id: uuid.UUID | None = None
    library_criterion_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    guidance: str | None = Field(default=None, max_length=10_000)
    position: int = Field(default=0, ge=0, le=10_000)
    max_score: Decimal = Field(default=Decimal("0"), ge=0, max_digits=8, decimal_places=2)


class CriterionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    guidance: str | None = Field(default=None, max_length=10_000)
    position: int | None = Field(default=None, ge=0, le=10_000)
    max_score: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)


class CriterionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assignment_id: uuid.UUID
    item_id: uuid.UUID | None
    library_criterion_id: uuid.UUID | None
    title: str
    description: str | None
    position: int
    max_score: Decimal
    created_at: datetime
    updated_at: datetime


class CriterionAuthorRead(CriterionRead):
    guidance: str | None


class CourseCriterionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    guidance: str | None = Field(default=None, max_length=10_000)
    max_score: Decimal = Field(default=Decimal("0"), ge=0, max_digits=8, decimal_places=2)


class CourseCriterionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    created_by_id: uuid.UUID
    title: str
    description: str | None
    guidance: str | None
    max_score: Decimal
    usage_count: int
    created_at: datetime
    updated_at: datetime


class AssignmentPublishRequest(BaseModel):
    student_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_student_ids(self) -> "AssignmentPublishRequest":
        if self.student_ids is not None and len(set(self.student_ids)) != len(self.student_ids):
            raise ValueError("student_ids must be unique")
        return self


class AssignmentRecipientRead(BaseModel):
    student: UserRead
    status: RecipientStatus
    assigned_at: datetime
    last_activity_at: datetime | None
    completed_at: datetime | None
    is_overdue: bool


class AssignmentDetails(AssignmentRead):
    items: list[AssignmentItemRead]
    criteria: list[CriterionRead]
    topics: list[TopicRead]
    recipient_status: RecipientStatus | None = None
    is_overdue: bool = False


class AssignmentAuthoringDetails(AssignmentRead):
    items: list[AssignmentItemAuthorRead]
    criteria: list[CriterionAuthorRead]
    topics: list[TopicRead]
    recipients: list[AssignmentRecipientRead]


class SubmissionCreate(BaseModel):
    pass


class SubmissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assignment_id: uuid.UUID
    student_id: uuid.UUID
    attempt_number: int
    status: SubmissionStatus
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AnswerUpsert(BaseModel):
    content: dict[str, Any]


class SubmissionAnswerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    item_id: uuid.UUID
    content: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class SubmissionDetails(SubmissionRead):
    answers: list[SubmissionAnswerRead]


class AttachmentMetadataCreate(BaseModel):
    answer_id: uuid.UUID | None = None
    original_filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=150)
    size_bytes: int = Field(ge=1, le=100 * 1024 * 1024)
    checksum_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")


class AttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    answer_id: uuid.UUID | None
    object_key: str
    original_filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    created_at: datetime


class SubmissionFullDetails(SubmissionRead):
    answers: list[SubmissionAnswerRead]
    attachments: list[AttachmentRead]


class ReviewUpdate(BaseModel):
    summary: str | None = Field(default=None, max_length=20_000)


class CriterionScoreUpsert(BaseModel):
    score: Decimal = Field(ge=0, max_digits=8, decimal_places=2)
    comment: str | None = Field(default=None, max_length=5000)


class CriterionScoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    review_id: uuid.UUID
    criterion_id: uuid.UUID
    score: Decimal
    comment: str | None


class ReviewCommentCreate(BaseModel):
    item_id: uuid.UUID | None = None
    answer_id: uuid.UUID | None = None
    kind: ReviewCommentKind
    body: str = Field(min_length=1, max_length=10_000)
    anchor: dict[str, Any] | None = None


class ReviewCommentUpdate(BaseModel):
    kind: ReviewCommentKind | None = None
    body: str | None = Field(default=None, min_length=1, max_length=10_000)
    anchor: dict[str, Any] | None = None
    status: ReviewCommentStatus | None = None


class ReviewCommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    review_id: uuid.UUID
    item_id: uuid.UUID | None
    answer_id: uuid.UUID | None
    author_user_id: uuid.UUID | None
    source: ReviewCommentSource
    kind: ReviewCommentKind
    status: ReviewCommentStatus
    body: str
    anchor: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class ReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    reviewer_id: uuid.UUID
    status: ReviewStatus
    total_score: Decimal
    summary: str | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReviewDetails(ReviewRead):
    scores: list[CriterionScoreRead]
    comments: list[ReviewCommentRead]
