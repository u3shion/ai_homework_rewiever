import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.academic import CourseStatus, EnrollmentStatus, LessonStatus
from app.models.assignments import RecipientStatus
from app.models.learning_plans import (
    LearningPlanItemKind,
    LearningPlanItemStatus,
    LearningPlanPriority,
)


class DashboardLesson(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    title: str
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    status: LessonStatus


class StudentDashboardCourse(BaseModel):
    id: uuid.UUID
    title: str
    status: CourseStatus
    subject_id: uuid.UUID
    subject_name: str
    subject_color: str | None
    teacher_id: uuid.UUID
    teacher_name: str
    enrollment_status: EnrollmentStatus
    next_lesson_at: datetime | None
    pending_assignment_count: int
    board_count: int


class StudentDashboardAssignment(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    title: str
    due_at: datetime | None
    recipient_status: RecipientStatus
    is_overdue: bool


class StudentDashboardPlanItem(BaseModel):
    id: uuid.UUID
    plan_id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    title: str
    kind: LearningPlanItemKind
    priority: LearningPlanPriority
    status: LearningPlanItemStatus
    estimated_minutes: int
    due_at: datetime | None


class StudentDashboardSummary(BaseModel):
    course_count: int
    upcoming_lesson_count: int
    pending_assignment_count: int
    overdue_assignment_count: int
    learning_plan_item_count: int


class StudentDashboard(BaseModel):
    student_id: uuid.UUID
    summary: StudentDashboardSummary
    courses: list[StudentDashboardCourse]
    upcoming_lessons: list[DashboardLesson]
    assignments: list[StudentDashboardAssignment]
    learning_plan_items: list[StudentDashboardPlanItem]


class TeacherDashboardCourse(BaseModel):
    id: uuid.UUID
    title: str
    status: CourseStatus
    subject_id: uuid.UUID
    subject_name: str
    subject_color: str | None
    student_count: int
    upcoming_lesson_count: int
    review_queue_count: int
    board_count: int


class TeacherDashboardReviewItem(BaseModel):
    submission_id: uuid.UUID
    assignment_id: uuid.UUID
    assignment_title: str
    course_id: uuid.UUID
    course_title: str
    student_id: uuid.UUID
    student_name: str
    submitted_at: datetime
    recipient_status: RecipientStatus


class TeacherDashboardSummary(BaseModel):
    course_count: int
    student_count: int
    upcoming_lesson_count: int
    review_queue_count: int


class TeacherDashboard(BaseModel):
    teacher_id: uuid.UUID
    summary: TeacherDashboardSummary
    courses: list[TeacherDashboardCourse]
    upcoming_lessons: list[DashboardLesson]
    review_queue: list[TeacherDashboardReviewItem]
