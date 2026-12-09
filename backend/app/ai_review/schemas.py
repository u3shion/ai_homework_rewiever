import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.assignments import ReviewCommentKind


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AICriterionAssessmentOutput(StrictModel):
    criterion_id: uuid.UUID
    suggested_score: float | None = Field(default=None, ge=0)
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(min_length=1, max_length=3000)
    evidence: list[str] = Field(default_factory=list, max_length=5)
    needs_review: bool = True


class AIReviewFindingOutput(StrictModel):
    item_id: uuid.UUID | None = None
    answer_id: uuid.UUID | None = None
    kind: ReviewCommentKind
    body: str = Field(min_length=1, max_length=5000)
    evidence: str | None = Field(default=None, max_length=2000)
    confidence: float = Field(ge=0, le=1)


class SubmissionAIReviewOutput(StrictModel):
    summary: str = Field(min_length=1, max_length=5000)
    strengths: list[str] = Field(default_factory=list, max_length=10)
    criterion_assessments: list[AICriterionAssessmentOutput] = Field(max_length=50)
    findings: list[AIReviewFindingOutput] = Field(default_factory=list, max_length=30)
    recommendations: list[str] = Field(default_factory=list, max_length=12)
    limitations: list[str] = Field(default_factory=list, max_length=12)
