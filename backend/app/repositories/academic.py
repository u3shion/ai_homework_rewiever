import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStatus,
    EnrollmentStatus,
    Lesson,
    LessonParticipant,
    LessonPlanItem,
    LessonStatus,
    LessonTopic,
    Subject,
    Topic,
)
from app.models.student_teacher import StudentTeacher
from app.models.user import User, UserRole


class AcademicRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_subject(self, subject_id: uuid.UUID) -> Subject | None:
        return await self.db.get(Subject, subject_id)

    async def list_subjects(self, *, include_archived: bool) -> list[Subject]:
        query = select(Subject)
        if not include_archived:
            query = query.where(Subject.is_archived.is_(False))
        result = await self.db.scalars(query.order_by(Subject.name))
        return list(result)

    async def get_topic(self, topic_id: uuid.UUID) -> Topic | None:
        return await self.db.get(Topic, topic_id)

    async def list_topics(self, subject_id: uuid.UUID, *, include_archived: bool) -> list[Topic]:
        query = select(Topic).where(Topic.subject_id == subject_id)
        if not include_archived:
            query = query.where(Topic.is_archived.is_(False))
        result = await self.db.scalars(query.order_by(Topic.position, Topic.title))
        return list(result)

    async def get_course(self, course_id: uuid.UUID) -> Course | None:
        return await self.db.get(Course, course_id)

    async def list_courses_for_user(self, user: User) -> list[Course]:
        query = select(Course)
        if user.role is UserRole.TEACHER:
            query = query.where(Course.teacher_id == user.id)
        elif user.role is UserRole.STUDENT:
            query = query.join(CourseEnrollment, CourseEnrollment.course_id == Course.id).where(
                CourseEnrollment.student_id == user.id,
                CourseEnrollment.status != EnrollmentStatus.REMOVED,
                Course.status.in_([CourseStatus.ACTIVE, CourseStatus.COMPLETED]),
            )
        result = await self.db.scalars(query.order_by(Course.created_at.desc()))
        return list(result.unique())

    async def get_enrollment(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> CourseEnrollment | None:
        return await self.db.get(CourseEnrollment, (course_id, student_id))

    async def list_course_students(
        self, course_id: uuid.UUID, *, include_removed: bool = False
    ) -> list[tuple[CourseEnrollment, User]]:
        query = (
            select(CourseEnrollment, User)
            .join(User, User.id == CourseEnrollment.student_id)
            .where(CourseEnrollment.course_id == course_id)
        )
        if not include_removed:
            query = query.where(CourseEnrollment.status != EnrollmentStatus.REMOVED)
        rows = (await self.db.execute(query.order_by(User.full_name))).all()
        return [(row[0], row[1]) for row in rows]

    async def list_active_student_ids(self, course_id: uuid.UUID) -> list[uuid.UUID]:
        result = await self.db.scalars(
            select(CourseEnrollment.student_id).where(
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.status == EnrollmentStatus.ACTIVE,
            )
        )
        return list(result)

    async def has_teacher_student_link(self, teacher_id: uuid.UUID, student_id: uuid.UUID) -> bool:
        return (await self.db.get(StudentTeacher, (teacher_id, student_id))) is not None

    async def get_lesson(self, lesson_id: uuid.UUID) -> Lesson | None:
        return await self.db.get(Lesson, lesson_id)

    async def list_lessons_for_user(
        self,
        user: User,
        *,
        starts_from: datetime | None,
        starts_to: datetime | None,
    ) -> list[Lesson]:
        query = select(Lesson)
        if user.role is not UserRole.ADMIN:
            query = query.join(LessonParticipant, LessonParticipant.lesson_id == Lesson.id).where(
                LessonParticipant.user_id == user.id
            )
        if user.role is UserRole.STUDENT:
            query = query.join(Course, Course.id == Lesson.course_id).where(
                or_(
                    Course.status.in_([CourseStatus.ACTIVE, CourseStatus.COMPLETED]),
                    Lesson.status.in_([LessonStatus.COMPLETED, LessonStatus.CANCELLED]),
                )
            )
        if starts_from:
            query = query.where(Lesson.scheduled_start_at >= starts_from)
        if starts_to:
            query = query.where(Lesson.scheduled_start_at < starts_to)
        result = await self.db.scalars(query.order_by(Lesson.scheduled_start_at))
        return list(result.unique())

    async def list_course_lessons(self, course_id: uuid.UUID) -> list[Lesson]:
        result = await self.db.scalars(
            select(Lesson).where(Lesson.course_id == course_id).order_by(Lesson.scheduled_start_at)
        )
        return list(result)

    async def list_scheduled_course_lessons(self, course_id: uuid.UUID) -> list[Lesson]:
        result = await self.db.scalars(
            select(Lesson).where(
                Lesson.course_id == course_id,
                Lesson.status == LessonStatus.SCHEDULED,
            )
        )
        return list(result)

    async def is_lesson_participant(self, lesson_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        return await self.db.get(LessonParticipant, (lesson_id, user_id)) is not None

    async def get_plan_item(self, item_id: uuid.UUID) -> LessonPlanItem | None:
        return await self.db.get(LessonPlanItem, item_id)

    async def list_plan_items(self, lesson_id: uuid.UUID) -> list[LessonPlanItem]:
        result = await self.db.scalars(
            select(LessonPlanItem)
            .where(LessonPlanItem.lesson_id == lesson_id)
            .order_by(LessonPlanItem.position, LessonPlanItem.created_at)
        )
        return list(result)

    async def list_lesson_topics(self, lesson_id: uuid.UUID) -> list[tuple[LessonTopic, Topic]]:
        rows = (
            await self.db.execute(
                select(LessonTopic, Topic)
                .join(Topic, Topic.id == LessonTopic.topic_id)
                .where(LessonTopic.lesson_id == lesson_id)
                .order_by(Topic.position, Topic.title)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def list_lesson_participants(
        self, lesson_id: uuid.UUID
    ) -> list[tuple[LessonParticipant, User]]:
        rows = (
            await self.db.execute(
                select(LessonParticipant, User)
                .join(User, User.id == LessonParticipant.user_id)
                .where(LessonParticipant.lesson_id == lesson_id)
                .order_by(LessonParticipant.role, User.full_name)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]
