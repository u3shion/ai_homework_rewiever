import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.analysis.schemas import Difficulty, LearningPlanItem, TimeAllocation


class LessonTopicAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic_id: uuid.UUID | None
    topic_title: str
    mastery_score: int | None
    confidence: float
    evidence: list[str]
    needs_review: bool


class LessonAnalysisRead(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    transcript_id: uuid.UUID
    student_id: uuid.UUID
    provider: str
    model_name: str
    prompt_version: str
    transcript_speaker_revision: int
    summary: str
    key_points: list[str]
    strengths: list[str]
    difficulties: list[Difficulty]
    time_allocation: list[TimeAllocation]
    topic_assessments: list[LessonTopicAssessmentRead]
    recommendations: list[str]
    learning_plan: list[LearningPlanItem]
    limitations: list[str]
    created_at: datetime
    updated_at: datetime
