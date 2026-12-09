import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.learning_plans import (
    LearningPlanItemKind,
    LearningPlanItemSource,
    LearningPlanItemStatus,
    LearningPlanPriority,
    LearningPlanStatus,
)


class LearningPlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    summary: str | None = Field(default=None, min_length=3, max_length=2000)
    objective: str | None = Field(default=None, min_length=3, max_length=1000)


class LearningPlanItemCreate(BaseModel):
    topic_id: uuid.UUID | None = None
    kind: LearningPlanItemKind
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=1200)
    expected_outcome: str = Field(min_length=3, max_length=600)
    priority: LearningPlanPriority
    estimated_minutes: int = Field(ge=5, le=240)
    due_at: datetime | None = None
    position: int = Field(default=0, ge=0)


class LearningPlanItemUpdate(BaseModel):
    topic_id: uuid.UUID | None = None
    kind: LearningPlanItemKind | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=1200)
    expected_outcome: str | None = Field(default=None, min_length=3, max_length=600)
    priority: LearningPlanPriority | None = None
    estimated_minutes: int | None = Field(default=None, ge=5, le=240)
    due_at: datetime | None = None
    position: int | None = Field(default=None, ge=0)


class LearningPlanItemStatusUpdate(BaseModel):
    status: LearningPlanItemStatus


class LearningPlanItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID
    topic_id: uuid.UUID | None
    kind: LearningPlanItemKind
    source: LearningPlanItemSource
    title: str
    description: str
    expected_outcome: str
    priority: LearningPlanPriority
    estimated_minutes: int
    due_at: datetime | None
    position: int
    status: LearningPlanItemStatus
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LearningPlanRead(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    student_id: uuid.UUID
    version: int
    status: LearningPlanStatus
    title: str
    summary: str
    objective: str
    provider: str
    model_name: str
    prompt_version: str
    limitations: list[str]
    published_at: datetime | None
    published_by_id: uuid.UUID | None
    items: list[LearningPlanItemRead]
    created_at: datetime
    updated_at: datetime
