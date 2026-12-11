import uuid
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import Lesson
from app.models.assignments import RecipientStatus
from app.repositories.dashboard import DashboardRepository
from app.schemas.dashboard import (
    DashboardLesson,
    StudentDashboard,
    StudentDashboardAssignment,
    StudentDashboardCourse,
    StudentDashboardPlanItem,
    StudentDashboardSummary,
    TeacherDashboard,
    TeacherDashboardCourse,
    TeacherDashboardReviewItem,
    TeacherDashboardSummary,
)


class DashboardService:
    def __init__(self, db: AsyncSession) -> None:
        self.repo = DashboardRepository(db)

    async def for_student(self, student_id: uuid.UUID) -> StudentDashboard:
        now = datetime.now(UTC)
        course_rows = await self.repo.student_courses(student_id)
        lesson_rows = await self.repo.student_upcoming_lessons(student_id, now)
        assignment_rows = await self.repo.student_assignments(student_id)
        plan_rows = await self.repo.student_learning_plan_items(student_id)
        board_counts = await self.repo.active_board_counts(student_id=student_id)

        next_lesson_by_course: dict[uuid.UUID, datetime] = {}
        for lesson, _course in lesson_rows:
            next_lesson_by_course.setdefault(
                lesson.course_id, lesson.scheduled_start_at
            )
        assignment_counts = Counter(
            assignment.course_id for assignment, _recipient, _course in assignment_rows
        )
        assignments = [
            StudentDashboardAssignment(
                id=assignment.id,
                course_id=assignment.course_id,
                course_title=course.title,
                title=assignment.title,
                due_at=assignment.due_at,
                recipient_status=recipient.status,
                is_overdue=self._is_overdue(
                    assignment.due_at, recipient.status, now
                ),
            )
            for assignment, recipient, course in assignment_rows
        ]
        courses = [
            StudentDashboardCourse(
                id=course.id,
                title=course.title,
                status=course.status,
                subject_id=subject.id,
                subject_name=subject.name,
                subject_color=subject.color,
                teacher_id=teacher.id,
                teacher_name=teacher.full_name,
                enrollment_status=enrollment.status,
                next_lesson_at=next_lesson_by_course.get(course.id),
                pending_assignment_count=assignment_counts[course.id],
                board_count=board_counts.get(course.id, 0),
            )
            for course, subject, teacher, enrollment in course_rows
        ]
        upcoming_lessons = [
            self._lesson(lesson, course.title) for lesson, course in lesson_rows
        ]
        plan_items = [
            StudentDashboardPlanItem(
                id=item.id,
                plan_id=plan.id,
                course_id=plan.course_id,
                course_title=course.title,
                title=item.title,
                kind=item.kind,
                priority=item.priority,
                status=item.status,
                estimated_minutes=item.estimated_minutes,
                due_at=item.due_at,
            )
            for plan, item, course in plan_rows
        ]
        return StudentDashboard(
            student_id=student_id,
            summary=StudentDashboardSummary(
                course_count=len(courses),
                upcoming_lesson_count=len(upcoming_lessons),
                pending_assignment_count=len(assignments),
                overdue_assignment_count=sum(item.is_overdue for item in assignments),
                learning_plan_item_count=len(plan_items),
            ),
            courses=courses,
            upcoming_lessons=upcoming_lessons[:10],
            assignments=assignments[:20],
            learning_plan_items=plan_items[:20],
        )

    async def for_teacher(self, teacher_id: uuid.UUID) -> TeacherDashboard:
        now = datetime.now(UTC)
        course_rows = await self.repo.teacher_courses(teacher_id)
        lesson_rows = await self.repo.teacher_upcoming_lessons(teacher_id, now)
        review_rows = await self.repo.teacher_review_queue(teacher_id)
        board_counts = await self.repo.active_board_counts()
        student_counts = await self.repo.teacher_student_counts(teacher_id)
        distinct_students = await self.repo.teacher_distinct_student_count(teacher_id)

        lesson_counts = Counter(lesson.course_id for lesson, _course in lesson_rows)
        review_counts = Counter(
            assignment.course_id
            for _submission, assignment, _course, _student, _recipient in review_rows
        )
        courses = [
            TeacherDashboardCourse(
                id=course.id,
                title=course.title,
                status=course.status,
                subject_id=subject.id,
                subject_name=subject.name,
                subject_color=subject.color,
                student_count=student_counts.get(course.id, 0),
                upcoming_lesson_count=lesson_counts[course.id],
                review_queue_count=review_counts[course.id],
                board_count=board_counts.get(course.id, 0),
            )
            for course, subject in course_rows
        ]
        upcoming_lessons = [
            self._lesson(lesson, course.title) for lesson, course in lesson_rows
        ]
        review_queue = [
            TeacherDashboardReviewItem(
                submission_id=submission.id,
                assignment_id=assignment.id,
                assignment_title=assignment.title,
                course_id=course.id,
                course_title=course.title,
                student_id=student.id,
                student_name=student.full_name,
                submitted_at=submission.submitted_at,
                recipient_status=recipient.status,
            )
            for submission, assignment, course, student, recipient in review_rows
            if submission.submitted_at is not None
        ]
        return TeacherDashboard(
            teacher_id=teacher_id,
            summary=TeacherDashboardSummary(
                course_count=len(courses),
                student_count=distinct_students,
                upcoming_lesson_count=len(upcoming_lessons),
                review_queue_count=len(review_queue),
            ),
            courses=courses,
            upcoming_lessons=upcoming_lessons[:10],
            review_queue=review_queue[:20],
        )

    @staticmethod
    def _lesson(lesson: Lesson, course_title: str) -> DashboardLesson:
        return DashboardLesson(
            id=lesson.id,
            course_id=lesson.course_id,
            course_title=course_title,
            title=lesson.title,
            scheduled_start_at=lesson.scheduled_start_at,
            scheduled_end_at=lesson.scheduled_end_at,
            status=lesson.status,
        )

    @staticmethod
    def _is_overdue(
        due_at: datetime | None,
        recipient_status: RecipientStatus,
        now: datetime,
    ) -> bool:
        if due_at is None or recipient_status in {
            RecipientStatus.SUBMITTED,
            RecipientStatus.IN_REVIEW,
            RecipientStatus.GRADED,
        }:
            return False
        normalized_due_at = due_at if due_at.tzinfo else due_at.replace(tzinfo=UTC)
        return normalized_due_at < now
