import uuid

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LearningPlanItemOutput(StrictModel):
    topic_id: uuid.UUID | None = None
    kind: str = Field(pattern="^(review|practice|assessment)$")
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=1200)
    expected_outcome: str = Field(min_length=3, max_length=600)
    priority: str = Field(pattern="^(low|medium|high)$")
    estimated_minutes: int = Field(ge=5, le=240)
    target_days: int = Field(ge=1, le=30)


class LearningPlanOutput(StrictModel):
    title: str = Field(min_length=3, max_length=200)
    summary: str = Field(min_length=3, max_length=2000)
    objective: str = Field(min_length=3, max_length=1000)
    items: list[LearningPlanItemOutput] = Field(min_length=1, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=10)
