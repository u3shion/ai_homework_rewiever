import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.academic import (
    AttendanceStatus,
    CourseStatus,
    EnrollmentStatus,
    LessonStatus,
    LessonTopicGoal,
    ParticipantRole,
)
from app.schemas.user import UserRead


class SubjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    owner_id: uuid.UUID | None = None


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    is_archived: bool | None = None


class SubjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    description: str | None
    color: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class TopicCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    parent_id: uuid.UUID | None = None
    position: int = Field(default=0, ge=0, le=100_000)


class TopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    parent_id: uuid.UUID | None = None
    position: int | None = Field(default=None, ge=0, le=100_000)
    is_archived: bool | None = None


class TopicRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    parent_id: uuid.UUID | None
    title: str
    description: str | None
    position: int
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class CourseCreate(BaseModel):
    subject_id: uuid.UUID
    teacher_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "CourseCreate":
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("ends_on must not be earlier than starts_on")
        return self


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    starts_on: date | None = None
    ends_on: date | None = None
    status: CourseStatus | None = None


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    teacher_id: uuid.UUID
    created_by_id: uuid.UUID
    title: str
    description: str | None
    status: CourseStatus
    starts_on: date | None
    ends_on: date | None
    created_at: datetime
    updated_at: datetime


class CourseStudentRead(BaseModel):
    student: UserRead
    status: EnrollmentStatus
    enrolled_at: datetime
    ended_at: datetime | None


class LessonCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    topic_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_schedule(self) -> "LessonCreate":
        if self.scheduled_start_at.tzinfo is None or self.scheduled_end_at.tzinfo is None:
            raise ValueError("Lesson schedule must include a timezone")
        if self.scheduled_end_at <= self.scheduled_start_at:
            raise ValueError("scheduled_end_at must be later than scheduled_start_at")
        if len(set(self.topic_ids)) != len(self.topic_ids):
            raise ValueError("topic_ids must be unique")
        return self


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None


class LessonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    created_by_id: uuid.UUID
    title: str
    description: str | None
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    actual_started_at: datetime | None
    actual_ended_at: datetime | None
    status: LessonStatus
    created_at: datetime
    updated_at: datetime


class LessonPlanItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    position: int = Field(default=0, ge=0, le=10_000)


class LessonPlanItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    position: int | None = Field(default=None, ge=0, le=10_000)
    is_completed: bool | None = None


class LessonPlanItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    title: str
    position: int
    is_completed: bool
    completed_at: datetime | None
    created_at: datetime


class LessonTopicLink(BaseModel):
    goal: LessonTopicGoal = LessonTopicGoal.PRACTICE


class LessonTopicRead(BaseModel):
    topic: TopicRead
    goal: LessonTopicGoal


class LessonParticipantRead(BaseModel):
    user: UserRead
    role: ParticipantRole
    attendance_status: AttendanceStatus


class LessonVideoCallRead(BaseModel):
    provider: str
    external_id: str
    join_url: str
    created_at: datetime


class LessonVideoCallTokenRead(BaseModel):
    provider: str
    server_url: str
    room_name: str
    token: str


class AttendanceUpdate(BaseModel):
    attendance_status: AttendanceStatus


class LessonDetails(LessonRead):
    plan_items: list[LessonPlanItemRead]
    topics: list[LessonTopicRead]
    participants: list[LessonParticipantRead]
    video_call: LessonVideoCallRead | None
