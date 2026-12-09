import uuid
from dataclasses import dataclass
from typing import Protocol

from app.learning_plan.schemas import LearningPlanOutput

LEARNING_PLAN_VERSION = "v1"


@dataclass(frozen=True, slots=True)
class LearningPlanTopicContext:
    id: uuid.UUID
    title: str
    mastery_score: int
    confidence: float
    trend: str
    needs_attention: bool
    evidence_count: int


@dataclass(frozen=True, slots=True)
class LearningPlanContext:
    course_title: str
    student_name: str
    topics: list[LearningPlanTopicContext]
    recommendations: list[str]
    completed_items: list[str]


class LearningPlanGenerator(Protocol):
    provider: str
    model_name: str
    prompt_version: str

    async def generate(self, context: LearningPlanContext) -> LearningPlanOutput: ...
