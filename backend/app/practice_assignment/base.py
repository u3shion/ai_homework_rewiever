import uuid
from dataclasses import dataclass
from typing import Protocol

from app.practice_assignment.schemas import PracticeAssignmentOutput

PRACTICE_ASSIGNMENT_VERSION = "v1"


@dataclass(frozen=True, slots=True)
class PracticeAssignmentContext:
    course_title: str
    student_name: str
    plan_item_title: str
    plan_item_description: str
    expected_outcome: str
    estimated_minutes: int
    topic_id: uuid.UUID | None
    topic_title: str | None
    mastery_score: int | None
    mastery_confidence: float | None
    recent_evidence: list[str]


class PracticeAssignmentGenerator(Protocol):
    provider: str
    model_name: str
    prompt_version: str

    async def generate(
        self, context: PracticeAssignmentContext
    ) -> PracticeAssignmentOutput: ...
