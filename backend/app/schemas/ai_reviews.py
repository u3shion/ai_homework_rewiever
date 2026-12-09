import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.ai_reviews import AIReviewStatus
from app.models.assignments import ReviewCommentKind


class AIReviewCriterionAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    criterion_id: uuid.UUID
    suggested_score: Decimal | None
    confidence: float
    rationale: str
    evidence: list[str]
    needs_review: bool


class AIReviewFindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID | None
    answer_id: uuid.UUID | None
    kind: ReviewCommentKind
    body: str
    evidence: str | None
    confidence: float


class AIReviewDraftRead(BaseModel):
    id: uuid.UUID
    submission_id: uuid.UUID
    provider: str
    model_name: str
    prompt_version: str
    status: AIReviewStatus
    suggested_total_score: Decimal | None
    summary: str
    strengths: list[str]
    criterion_assessments: list[AIReviewCriterionAssessmentRead]
    findings: list[AIReviewFindingRead]
    recommendations: list[str]
    limitations: list[str]
    applied_at: datetime | None
    applied_by_id: uuid.UUID | None
    applied_review_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
