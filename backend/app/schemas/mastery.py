import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.mastery.base import MasteryEvidenceSource, MasteryTrend


class MasteryEvidenceRead(BaseModel):
    source: MasteryEvidenceSource
    source_id: uuid.UUID
    title: str
    score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    occurred_at: datetime
    details: list[str]


class TopicMasteryRead(BaseModel):
    topic_id: uuid.UUID
    title: str
    mastery_score: int | None = Field(default=None, ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    trend: MasteryTrend
    evidence_count: int = Field(ge=0)
    lesson_evidence_count: int = Field(ge=0)
    homework_evidence_count: int = Field(ge=0)
    needs_attention: bool
    last_activity_at: datetime | None
    evidence: list[MasteryEvidenceRead]


class StudentMasteryProfileRead(BaseModel):
    course_id: uuid.UUID
    student_id: uuid.UUID
    overall_score: int | None = Field(default=None, ge=0, le=100)
    overall_confidence: float = Field(ge=0, le=1)
    topics: list[TopicMasteryRead]
    priority_topic_ids: list[uuid.UUID]
    recommendations: list[str]
    generated_at: datetime
