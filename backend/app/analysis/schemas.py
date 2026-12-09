import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Difficulty(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    evidence: str = Field(min_length=1, max_length=1000)
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    severity: int = Field(ge=1, le=5)

    @model_validator(mode="after")
    def validate_interval(self) -> "Difficulty":
        if (
            self.start_seconds is not None
            and self.end_seconds is not None
            and self.end_seconds < self.start_seconds
        ):
            raise ValueError("end_seconds must not be earlier than start_seconds")
        return self


class TimeAllocation(StrictModel):
    activity: str = Field(min_length=1, max_length=200)
    minutes: float = Field(ge=0)
    evidence: str = Field(min_length=1, max_length=500)


class TopicAssessmentOutput(StrictModel):
    topic_id: uuid.UUID | None = None
    topic_title: str = Field(min_length=1, max_length=200)
    mastery_score: int | None = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list, max_length=5)
    needs_review: bool


class LearningPlanItem(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    priority: Literal["high", "medium", "low"]
    estimated_minutes: int = Field(ge=1, le=240)
    topic_id: uuid.UUID | None = None


class LessonAnalysisOutput(StrictModel):
    summary: str = Field(min_length=1, max_length=5000)
    key_points: list[str] = Field(min_length=1, max_length=12)
    strengths: list[str] = Field(default_factory=list, max_length=10)
    difficulties: list[Difficulty] = Field(default_factory=list, max_length=10)
    time_allocation: list[TimeAllocation] = Field(min_length=1, max_length=12)
    topic_assessments: list[TopicAssessmentOutput] = Field(min_length=1, max_length=20)
    recommendations: list[str] = Field(min_length=1, max_length=12)
    learning_plan: list[LearningPlanItem] = Field(min_length=1, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=8)
