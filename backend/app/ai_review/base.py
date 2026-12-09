import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from app.ai_review.schemas import SubmissionAIReviewOutput

AI_REVIEW_VERSION = "v2"


@dataclass(frozen=True, slots=True)
class AIReviewAttachmentContext:
    filename: str
    content_type: str
    text: str | None


@dataclass(frozen=True, slots=True)
class AIReviewItemContext:
    id: uuid.UUID
    answer_id: uuid.UUID
    item_type: str
    title: str
    prompt: str
    max_score: Decimal
    reference_answer: dict[str, Any] | None
    answer: dict[str, Any]
    attachments: list[AIReviewAttachmentContext]


@dataclass(frozen=True, slots=True)
class AIReviewCriterionContext:
    id: uuid.UUID
    item_id: uuid.UUID | None
    title: str
    description: str | None
    guidance: str | None
    max_score: Decimal


@dataclass(frozen=True, slots=True)
class SubmissionAIReviewContext:
    assignment_title: str
    assignment_description: str | None
    assignment_instructions: str | None
    assignment_max_score: Decimal
    student_name: str
    attempt_number: int
    items: list[AIReviewItemContext]
    criteria: list[AIReviewCriterionContext]
    unsupported_attachments: list[str]


class SubmissionAIReviewAnalyzer(Protocol):
    provider: str
    model_name: str
    prompt_version: str

    async def analyze(
        self, context: SubmissionAIReviewContext
    ) -> SubmissionAIReviewOutput: ...
