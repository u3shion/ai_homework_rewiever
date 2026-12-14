import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStatus,
    EnrollmentStatus,
    Lesson,
    LessonParticipant,
    LessonStatus,
    Subject,
)
from app.models.assignments import (
    Assignment,
    AssignmentRecipient,
    AssignmentStatus,
    RecipientStatus,
    Submission,
    SubmissionStatus,
)
from app.models.boards import Board, BoardScope, BoardStatus, BoardStudent
from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemStatus,
    LearningPlanStatus,
)
from app.models.user import User


class DashboardRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def student_courses(
        self, student_id: uuid.UUID
    ) -> list[tuple[Course, Subject, User, CourseEnrollment]]:
        rows = (
            await self.db.execute(
                select(Course, Subject, User, CourseEnrollment)
                .join(Subject, Subject.id == Course.subject_id)
                .join(User, User.id == Course.teacher_id)
                .join(
                    CourseEnrollment,
                    CourseEnrollment.course_id == Course.id,
                )
                .where(
                    CourseEnrollment.student_id == student_id,
                    CourseEnrollment.status != EnrollmentStatus.REMOVED,
                    Course.status == CourseStatus.ACTIVE,
                )
                .order_by(Subject.name, Course.title)
            )
        ).all()
        return [(row[0], row[1], row[2], row[3]) for row in rows]

    async def teacher_courses(
        self, teacher_id: uuid.UUID
    ) -> list[tuple[Course, Subject]]:
        rows = (
            await self.db.execute(
                select(Course, Subject)
                .join(Subject, Subject.id == Course.subject_id)
                .where(Course.teacher_id == teacher_id)
                .order_by(Subject.name, Course.title)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def student_upcoming_lessons(
        self, student_id: uuid.UUID, now: datetime
    ) -> list[tuple[Lesson, Course]]:
        rows = (
            await self.db.execute(
                select(Lesson, Course)
                .join(Course, Course.id == Lesson.course_id)
                .join(
                    LessonParticipant,
                    LessonParticipant.lesson_id == Lesson.id,
                )
                .where(
                    LessonParticipant.user_id == student_id,
                    Course.status == CourseStatus.ACTIVE,
                    Lesson.status.in_(
                        [LessonStatus.SCHEDULED, LessonStatus.IN_PROGRESS]
                    ),
                    Lesson.scheduled_end_at >= now,
                )
                .order_by(Lesson.scheduled_start_at)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def teacher_upcoming_lessons(
        self, teacher_id: uuid.UUID, now: datetime
    ) -> list[tuple[Lesson, Course]]:
        rows = (
            await self.db.execute(
                select(Lesson, Course)
                .join(Course, Course.id == Lesson.course_id)
                .where(
                    Course.teacher_id == teacher_id,
                    Lesson.status.in_(
                        [LessonStatus.SCHEDULED, LessonStatus.IN_PROGRESS]
                    ),
                    Lesson.scheduled_end_at >= now,
                )
                .order_by(Lesson.scheduled_start_at)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def student_assignments(
        self, student_id: uuid.UUID
    ) -> list[tuple[Assignment, AssignmentRecipient, Course]]:
        rows = (
            await self.db.execute(
                select(Assignment, AssignmentRecipient, Course)
                .join(
                    AssignmentRecipient,
                    AssignmentRecipient.assignment_id == Assignment.id,
                )
                .join(Course, Course.id == Assignment.course_id)
                .where(
                    AssignmentRecipient.student_id == student_id,
                    Course.status == CourseStatus.ACTIVE,
                    Assignment.status == AssignmentStatus.PUBLISHED,
                    AssignmentRecipient.status != RecipientStatus.GRADED,
                )
                .order_by(Assignment.due_at.asc().nulls_last(), Assignment.title)
            )
        ).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def student_learning_plan_items(
        self, student_id: uuid.UUID
    ) -> list[tuple[LearningPlan, LearningPlanItem, Course]]:
        rows = (
            await self.db.execute(
                select(LearningPlan, LearningPlanItem, Course)
                .join(
                    LearningPlanItem,
                    LearningPlanItem.plan_id == LearningPlan.id,
                )
                .join(Course, Course.id == LearningPlan.course_id)
                .where(
                    LearningPlan.student_id == student_id,
                    LearningPlan.status == LearningPlanStatus.PUBLISHED,
                    LearningPlanItem.status.in_(
                        [
                            LearningPlanItemStatus.TODO,
                            LearningPlanItemStatus.IN_PROGRESS,
                        ]
                    ),
                )
                .order_by(
                    LearningPlanItem.due_at.asc().nulls_last(),
                    LearningPlanItem.position,
                )
            )
        ).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def teacher_review_queue(
        self, teacher_id: uuid.UUID
    ) -> list[tuple[Submission, Assignment, Course, User, AssignmentRecipient]]:
        rows = (
            await self.db.execute(
                select(
                    Submission,
                    Assignment,
                    Course,
                    User,
                    AssignmentRecipient,
                )
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .join(Course, Course.id == Assignment.course_id)
                .join(User, User.id == Submission.student_id)
                .join(
                    AssignmentRecipient,
                    (AssignmentRecipient.assignment_id == Submission.assignment_id)
                    & (AssignmentRecipient.student_id == Submission.student_id),
                )
                .where(
                    Course.teacher_id == teacher_id,
                    Submission.status == SubmissionStatus.SUBMITTED,
                    AssignmentRecipient.status.in_(
                        [RecipientStatus.SUBMITTED, RecipientStatus.IN_REVIEW]
                    ),
                )
                .order_by(Submission.submitted_at)
            )
        ).all()
        return [(row[0], row[1], row[2], row[3], row[4]) for row in rows]

    async def active_board_counts(
        self, *, student_id: uuid.UUID | None = None
    ) -> dict[uuid.UUID, int]:
        query = (
            select(Board.course_id, func.count(func.distinct(Board.id)))
            .where(
                Board.status == BoardStatus.ACTIVE,
                Board.scope == BoardScope.SHARED,
            )
            .group_by(Board.course_id)
        )
        if student_id is not None:
            query = query.join(BoardStudent, BoardStudent.board_id == Board.id).where(
                BoardStudent.student_id == student_id
            )
        rows = (await self.db.execute(query)).all()
        return {row[0]: row[1] for row in rows}

    async def teacher_student_counts(
        self, teacher_id: uuid.UUID
    ) -> dict[uuid.UUID, int]:
        rows = (
            await self.db.execute(
                select(
                    CourseEnrollment.course_id,
                    func.count(CourseEnrollment.student_id),
                )
                .join(Course, Course.id == CourseEnrollment.course_id)
                .where(
                    Course.teacher_id == teacher_id,
                    CourseEnrollment.status != EnrollmentStatus.REMOVED,
                )
                .group_by(CourseEnrollment.course_id)
            )
        ).all()
        return {row[0]: row[1] for row in rows}

    async def teacher_distinct_student_count(self, teacher_id: uuid.UUID) -> int:
        value = await self.db.scalar(
            select(func.count(func.distinct(CourseEnrollment.student_id)))
            .join(Course, Course.id == CourseEnrollment.course_id)
            .where(
                Course.teacher_id == teacher_id,
                CourseEnrollment.status != EnrollmentStatus.REMOVED,
            )
        )
        return int(value or 0)
