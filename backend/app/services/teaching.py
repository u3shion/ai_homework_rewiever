import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import (
    AttendanceStatus,
    Course,
    CourseEnrollment,
    CourseStatus,
    EnrollmentStatus,
    Lesson,
    LessonParticipant,
    LessonPlanItem,
    LessonStatus,
    LessonTopic,
    LessonTopicGoal,
    ParticipantRole,
)
from app.models.student_teacher import StudentTeacher
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.identity import IdentityRepository
from app.schemas.academic import (
    CourseCreate,
    CourseStudentRead,
    CourseUpdate,
    LessonCreate,
    LessonDetails,
    LessonParticipantRead,
    LessonPlanItemCreate,
    LessonPlanItemUpdate,
    LessonRead,
    LessonTopicRead,
    LessonUpdate,
    LessonVideoCallRead,
    LessonVideoCallTokenRead,
)
from app.services.audit import add_audit_log
from app.services.recordings import RecordingService
from app.storage.base import ObjectStorage
from app.video_calls.base import VideoCallGateway

COURSE_TRANSITIONS: dict[CourseStatus, set[CourseStatus]] = {
    CourseStatus.DRAFT: {CourseStatus.ACTIVE, CourseStatus.ARCHIVED},
    CourseStatus.ACTIVE: {CourseStatus.COMPLETED, CourseStatus.ARCHIVED},
    CourseStatus.COMPLETED: {CourseStatus.ARCHIVED},
    CourseStatus.ARCHIVED: set(),
}


class TeachingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AcademicRepository(db)
        self.identity_repo = IdentityRepository(db)

    async def list_courses(self, actor: User) -> list[Course]:
        return await self.repo.list_courses_for_user(actor)

    async def get_course_for_view(self, course_id: uuid.UUID, actor: User) -> Course:
        course = await self._get_course(course_id)
        if actor.role is UserRole.ADMIN or course.teacher_id == actor.id:
            return course
        enrollment = await self.repo.get_enrollment(course.id, actor.id)
        if (
            actor.role is UserRole.STUDENT
            and enrollment
            and enrollment.status is not EnrollmentStatus.REMOVED
            and course.status in {CourseStatus.ACTIVE, CourseStatus.COMPLETED}
        ):
            return course
        raise PermissionDeniedError("You do not have access to this course")

    async def create_course(self, payload: CourseCreate, actor: User) -> Course:
        subject = await self.repo.get_subject(payload.subject_id)
        if not subject or subject.is_archived:
            raise DomainValidationError("An active subject is required")
        teacher_id = actor.id if actor.role is UserRole.TEACHER else payload.teacher_id
        if not teacher_id:
            raise DomainValidationError(
                "teacher_id is required when an administrator creates a course"
            )
        if actor.role is UserRole.TEACHER and payload.teacher_id not in {None, actor.id}:
            raise PermissionDeniedError("A teacher can create only their own courses")
        teacher = await self.identity_repo.get_user_by_id(teacher_id)
        if not teacher or not teacher.is_active or teacher.role is not UserRole.TEACHER:
            raise DomainValidationError("Course teacher must be an active teacher")
        course = Course(
            subject_id=subject.id,
            teacher_id=teacher.id,
            created_by_id=actor.id,
            title=payload.title.strip(),
            description=payload.description,
            starts_on=payload.starts_on,
            ends_on=payload.ends_on,
        )
        self.db.add(course)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="course.created",
            target_type="course",
            target_id=str(course.id),
            details={"teacher_id": str(teacher.id), "subject_id": str(subject.id)},
        )
        await self.db.flush()
        await self.db.refresh(course)
        await self.db.commit()
        return course

    async def update_course(
        self, course_id: uuid.UUID, payload: CourseUpdate, actor: User
    ) -> Course:
        course = await self._get_managed_course(course_id, actor)
        updates = payload.model_dump(exclude_unset=True)
        next_status = updates.pop("status", None)
        if next_status is not None and next_status != course.status:
            if next_status not in COURSE_TRANSITIONS[course.status]:
                raise ConflictError(
                    f"Course cannot transition from {course.status.value} to {next_status.value}"
                )
            course.status = next_status
        starts_on = updates.get("starts_on", course.starts_on)
        ends_on = updates.get("ends_on", course.ends_on)
        if starts_on and ends_on and ends_on < starts_on:
            raise DomainValidationError("ends_on must not be earlier than starts_on")
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        for field, value in updates.items():
            setattr(course, field, value)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="course.updated",
            target_type="course",
            target_id=str(course.id),
            details={"fields": sorted(payload.model_fields_set)},
        )
        await self.db.flush()
        await self.db.refresh(course)
        await self.db.commit()
        return course

    async def list_course_students(
        self, course_id: uuid.UUID, actor: User
    ) -> list[CourseStudentRead]:
        await self.get_course_for_view(course_id, actor)
        if actor.role is UserRole.STUDENT:
            raise PermissionDeniedError("Students cannot view the course roster")
        rows = await self.repo.list_course_students(course_id)
        return [
            CourseStudentRead(
                student=student,
                status=enrollment.status,
                enrolled_at=enrollment.enrolled_at,
                ended_at=enrollment.ended_at,
            )
            for enrollment, student in rows
        ]

    async def enroll_student(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> CourseEnrollment:
        course = await self._get_managed_course(course_id, actor)
        if course.status in {CourseStatus.COMPLETED, CourseStatus.ARCHIVED}:
            raise ConflictError("Students cannot be enrolled in a closed course")
        student = await self.identity_repo.get_user_by_id(student_id)
        if not student or not student.is_active or student.role is not UserRole.STUDENT:
            raise DomainValidationError("An active student is required")
        linked = await self.repo.has_teacher_student_link(course.teacher_id, student.id)
        if actor.role is UserRole.TEACHER and not linked:
            raise PermissionDeniedError("The student must first be assigned to this teacher")
        if not linked:
            self.db.add(
                StudentTeacher(
                    teacher_id=course.teacher_id,
                    student_id=student.id,
                    created_by_id=actor.id,
                )
            )
        enrollment = await self.repo.get_enrollment(course.id, student.id)
        if enrollment and enrollment.status is not EnrollmentStatus.REMOVED:
            raise ConflictError("Student is already enrolled in this course")
        now = datetime.now(UTC)
        if enrollment:
            enrollment.status = EnrollmentStatus.ACTIVE
            enrollment.enrolled_at = now
            enrollment.ended_at = None
            enrollment.created_by_id = actor.id
        else:
            enrollment = CourseEnrollment(
                course_id=course.id,
                student_id=student.id,
                created_by_id=actor.id,
                status=EnrollmentStatus.ACTIVE,
            )
            self.db.add(enrollment)
        for lesson in await self.repo.list_scheduled_course_lessons(course.id):
            participant = await self.db.get(LessonParticipant, (lesson.id, student.id))
            if not participant:
                self.db.add(
                    LessonParticipant(
                        lesson_id=lesson.id,
                        user_id=student.id,
                        role=ParticipantRole.STUDENT,
                    )
                )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="course.student_enrolled",
            target_type="course_enrollment",
            target_id=f"{course.id}:{student.id}",
        )
        await self.db.commit()
        return enrollment

    async def remove_student(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> None:
        await self._get_managed_course(course_id, actor)
        enrollment = await self.repo.get_enrollment(course_id, student_id)
        if not enrollment or enrollment.status is EnrollmentStatus.REMOVED:
            raise ResourceNotFoundError("Course enrollment not found")
        enrollment.status = EnrollmentStatus.REMOVED
        enrollment.ended_at = datetime.now(UTC)
        for lesson in await self.repo.list_scheduled_course_lessons(course_id):
            participant = await self.db.get(LessonParticipant, (lesson.id, student_id))
            if participant:
                await self.db.delete(participant)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="course.student_removed",
            target_type="course_enrollment",
            target_id=f"{course_id}:{student_id}",
        )
        await self.db.commit()

    async def create_lesson(
        self, course_id: uuid.UUID, payload: LessonCreate, actor: User
    ) -> Lesson:
        course = await self._get_managed_course(course_id, actor)
        if course.status in {CourseStatus.COMPLETED, CourseStatus.ARCHIVED}:
            raise ConflictError("Lessons cannot be added to a closed course")
        topics = []
        for topic_id in payload.topic_ids:
            topic = await self.repo.get_topic(topic_id)
            if not topic or topic.subject_id != course.subject_id or topic.is_archived:
                raise DomainValidationError(
                    "Every lesson topic must be active and belong to the course subject"
                )
            topics.append(topic)
        lesson = Lesson(
            course_id=course.id,
            created_by_id=actor.id,
            title=payload.title.strip(),
            description=payload.description,
            scheduled_start_at=payload.scheduled_start_at,
            scheduled_end_at=payload.scheduled_end_at,
        )
        self.db.add(lesson)
        await self.db.flush()
        self.db.add(
            LessonParticipant(
                lesson_id=lesson.id,
                user_id=course.teacher_id,
                role=ParticipantRole.TEACHER,
            )
        )
        for student_id in await self.repo.list_active_student_ids(course.id):
            self.db.add(
                LessonParticipant(
                    lesson_id=lesson.id,
                    user_id=student_id,
                    role=ParticipantRole.STUDENT,
                )
            )
        for topic in topics:
            self.db.add(
                LessonTopic(
                    lesson_id=lesson.id,
                    topic_id=topic.id,
                    goal=LessonTopicGoal.PRACTICE,
                )
            )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.created",
            target_type="lesson",
            target_id=str(lesson.id),
            details={"course_id": str(course.id)},
        )
        await self.db.commit()
        return lesson

    async def list_lessons(
        self,
        actor: User,
        *,
        starts_from: datetime | None,
        starts_to: datetime | None,
    ) -> list[Lesson]:
        if starts_from and starts_from.tzinfo is None:
            raise DomainValidationError("starts_from must include a timezone")
        if starts_to and starts_to.tzinfo is None:
            raise DomainValidationError("starts_to must include a timezone")
        if starts_from and starts_to and starts_to <= starts_from:
            raise DomainValidationError("starts_to must be later than starts_from")
        return await self.repo.list_lessons_for_user(
            actor, starts_from=starts_from, starts_to=starts_to
        )

    async def list_course_lessons(self, course_id: uuid.UUID, actor: User) -> list[Lesson]:
        await self.get_course_for_view(course_id, actor)
        return await self.repo.list_course_lessons(course_id)

    async def get_lesson_details(self, lesson_id: uuid.UUID, actor: User) -> LessonDetails:
        lesson = await self._get_lesson_for_view(lesson_id, actor)
        plan_items = await self.repo.list_plan_items(lesson.id)
        topic_rows = await self.repo.list_lesson_topics(lesson.id)
        participant_rows = await self.repo.list_lesson_participants(lesson.id)
        return LessonDetails(
            **LessonRead.model_validate(lesson).model_dump(),
            plan_items=plan_items,
            topics=[LessonTopicRead(topic=topic, goal=link.goal) for link, topic in topic_rows],
            participants=[
                LessonParticipantRead(
                    user=user,
                    role=participant.role,
                    attendance_status=participant.attendance_status,
                )
                for participant, user in participant_rows
            ],
            video_call=self._video_call_read(lesson),
        )

    async def create_video_call(
        self,
        lesson_id: uuid.UUID,
        actor: User,
        gateway: VideoCallGateway,
    ) -> LessonVideoCallRead:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        existing = self._video_call_read(lesson)
        if existing:
            return existing
        if lesson.status in {LessonStatus.COMPLETED, LessonStatus.CANCELLED}:
            raise ConflictError("A video call cannot be created for a closed lesson")

        room_name = gateway.room_name(lesson.id)
        await gateway.ensure_room(room_name)
        lesson.video_call_provider = gateway.provider
        lesson.video_call_external_id = room_name
        lesson.video_call_join_url = gateway.server_url
        lesson.video_call_created_at = datetime.now(UTC)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.video_call_created",
            target_type="lesson",
            target_id=str(lesson.id),
            details={"provider": gateway.provider, "external_id": room_name},
        )
        await self.db.flush()
        await self.db.refresh(lesson)
        await self.db.commit()
        result = self._video_call_read(lesson)
        if not result:
            raise RuntimeError("Created video call was not persisted")
        return result

    async def create_video_call_token(
        self,
        lesson_id: uuid.UUID,
        actor: User,
        gateway: VideoCallGateway,
    ) -> LessonVideoCallTokenRead:
        lesson = await self._get_lesson_for_view(lesson_id, actor)
        video_call = self._video_call_read(lesson)
        if not video_call or video_call.provider != gateway.provider:
            raise ConflictError("The video room has not been created yet")
        if lesson.status in {LessonStatus.COMPLETED, LessonStatus.CANCELLED}:
            raise ConflictError("A closed lesson cannot be joined")
        return LessonVideoCallTokenRead(
            provider=gateway.provider,
            server_url=gateway.server_url,
            room_name=video_call.external_id,
            token=gateway.create_join_token(
                room_name=video_call.external_id,
                identity=str(actor.id),
                display_name=actor.full_name,
            ),
        )

    async def update_lesson(
        self, lesson_id: uuid.UUID, payload: LessonUpdate, actor: User
    ) -> Lesson:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        if lesson.status is not LessonStatus.SCHEDULED:
            raise ConflictError("Only a scheduled lesson can be edited")
        updates = payload.model_dump(exclude_unset=True)
        start = updates.get("scheduled_start_at", lesson.scheduled_start_at)
        end = updates.get("scheduled_end_at", lesson.scheduled_end_at)
        if start.tzinfo is None or end.tzinfo is None:
            raise DomainValidationError("Lesson schedule must include a timezone")
        if end <= start:
            raise DomainValidationError("scheduled_end_at must be later than scheduled_start_at")
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        for field, value in updates.items():
            setattr(lesson, field, value)
        await self.db.flush()
        await self.db.refresh(lesson)
        await self.db.commit()
        return lesson

    async def start_lesson(
        self,
        lesson_id: uuid.UUID,
        actor: User,
        gateway: VideoCallGateway,
        storage: ObjectStorage,
    ) -> Lesson:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        if lesson.status is not LessonStatus.SCHEDULED:
            raise ConflictError("Only a scheduled lesson can be started")
        await storage.ensure_ready()
        room_name = lesson.video_call_external_id or gateway.room_name(lesson.id)
        object_key = f"lessons/{lesson.id}/recordings/{uuid.uuid4()}.mp4"
        egress_id = await gateway.start_recording(
            room_name=room_name,
            object_key=object_key,
        )
        lesson.video_call_provider = gateway.provider
        lesson.video_call_external_id = room_name
        lesson.video_call_join_url = gateway.server_url
        lesson.video_call_created_at = lesson.video_call_created_at or datetime.now(UTC)
        lesson.video_call_egress_id = egress_id
        lesson.video_call_recording_object_key = object_key
        lesson.status = LessonStatus.IN_PROGRESS
        lesson.actual_started_at = datetime.now(UTC)
        await self._audit_lesson_transition(lesson, actor, "lesson.started")
        return lesson

    async def complete_lesson(
        self,
        lesson_id: uuid.UUID,
        actor: User,
        gateway: VideoCallGateway,
        storage: ObjectStorage,
        broker: JobBroker,
    ) -> Lesson:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        if lesson.status is not LessonStatus.IN_PROGRESS:
            raise ConflictError("Only an in-progress lesson can be completed")
        if not lesson.video_call_egress_id or not lesson.video_call_recording_object_key:
            raise ConflictError("The automatic lesson recording was not started")
        recording_result = await gateway.stop_recording(
            egress_id=lesson.video_call_egress_id,
            object_key=lesson.video_call_recording_object_key,
        )
        lesson.status = LessonStatus.COMPLETED
        lesson.actual_ended_at = datetime.now(UTC)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.completed",
            target_type="lesson",
            target_id=str(lesson.id),
        )
        await RecordingService(self.db, storage).register_automatic_recording(
            lesson.id,
            object_key=recording_result.object_key,
            size_bytes=recording_result.size_bytes,
            duration_seconds=recording_result.duration_seconds,
            actor=actor,
            broker=broker,
        )
        await self.db.refresh(lesson)
        return lesson

    async def cancel_lesson(
        self,
        lesson_id: uuid.UUID,
        actor: User,
        gateway: VideoCallGateway,
        storage: ObjectStorage,
    ) -> Lesson:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        if lesson.status not in {LessonStatus.SCHEDULED, LessonStatus.IN_PROGRESS}:
            raise ConflictError("This lesson can no longer be cancelled")
        if lesson.status is LessonStatus.IN_PROGRESS:
            if not lesson.video_call_egress_id or not lesson.video_call_recording_object_key:
                raise ConflictError("The automatic lesson recording was not started")
            recording_result = await gateway.stop_recording(
                egress_id=lesson.video_call_egress_id,
                object_key=lesson.video_call_recording_object_key,
            )
            await storage.delete_object(recording_result.object_key)
            lesson.video_call_egress_id = None
            lesson.video_call_recording_object_key = None
        lesson.status = LessonStatus.CANCELLED
        if lesson.actual_started_at:
            lesson.actual_ended_at = datetime.now(UTC)
        await self._audit_lesson_transition(lesson, actor, "lesson.cancelled")
        return lesson

    async def add_plan_item(
        self, lesson_id: uuid.UUID, payload: LessonPlanItemCreate, actor: User
    ) -> LessonPlanItem:
        lesson, _ = await self._get_managed_lesson(lesson_id, actor)
        if lesson.status is LessonStatus.CANCELLED:
            raise ConflictError("A cancelled lesson cannot be changed")
        item = LessonPlanItem(
            lesson_id=lesson.id,
            title=payload.title.strip(),
            position=payload.position,
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.commit()
        return item

    async def update_plan_item(
        self,
        lesson_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: LessonPlanItemUpdate,
        actor: User,
    ) -> LessonPlanItem:
        await self._get_managed_lesson(lesson_id, actor)
        item = await self.repo.get_plan_item(item_id)
        if not item or item.lesson_id != lesson_id:
            raise ResourceNotFoundError("Lesson plan item not found")
        updates = payload.model_dump(exclude_unset=True)
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        if "is_completed" in updates:
            item.completed_at = datetime.now(UTC) if updates["is_completed"] else None
        for field, value in updates.items():
            setattr(item, field, value)
        await self.db.commit()
        return item

    async def link_topic(
        self,
        lesson_id: uuid.UUID,
        topic_id: uuid.UUID,
        goal: LessonTopicGoal,
        actor: User,
    ) -> None:
        lesson, course = await self._get_managed_lesson(lesson_id, actor)
        topic = await self.repo.get_topic(topic_id)
        if not topic or topic.subject_id != course.subject_id or topic.is_archived:
            raise DomainValidationError("Topic must be active and belong to the course subject")
        link = await self.db.get(LessonTopic, (lesson.id, topic.id))
        if link:
            link.goal = goal
        else:
            self.db.add(LessonTopic(lesson_id=lesson.id, topic_id=topic.id, goal=goal))
        await self.db.commit()

    async def unlink_topic(self, lesson_id: uuid.UUID, topic_id: uuid.UUID, actor: User) -> None:
        await self._get_managed_lesson(lesson_id, actor)
        link = await self.db.get(LessonTopic, (lesson_id, topic_id))
        if not link:
            raise ResourceNotFoundError("Lesson topic link not found")
        await self.db.delete(link)
        await self.db.commit()

    async def update_attendance(
        self,
        lesson_id: uuid.UUID,
        user_id: uuid.UUID,
        attendance: AttendanceStatus,
        actor: User,
    ) -> None:
        await self._get_managed_lesson(lesson_id, actor)
        participant = await self.db.get(LessonParticipant, (lesson_id, user_id))
        if not participant:
            raise ResourceNotFoundError("Lesson participant not found")
        participant.attendance_status = attendance
        await self.db.commit()

    async def _get_course(self, course_id: uuid.UUID) -> Course:
        course = await self.repo.get_course(course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        return course

    async def _get_managed_course(self, course_id: uuid.UUID, actor: User) -> Course:
        course = await self._get_course(course_id)
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can change this course")
        return course

    async def _get_lesson_for_view(self, lesson_id: uuid.UUID, actor: User) -> Lesson:
        lesson = await self.repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        if actor.role is UserRole.ADMIN or await self.repo.is_lesson_participant(
            lesson.id, actor.id
        ):
            return lesson
        raise PermissionDeniedError("You do not have access to this lesson")

    async def _get_managed_lesson(self, lesson_id: uuid.UUID, actor: User) -> tuple[Lesson, Course]:
        lesson = await self.repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        course = await self._get_managed_course(lesson.course_id, actor)
        return lesson, course

    async def _audit_lesson_transition(self, lesson: Lesson, actor: User, action: str) -> None:
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action=action,
            target_type="lesson",
            target_id=str(lesson.id),
        )
        await self.db.flush()
        await self.db.refresh(lesson)
        await self.db.commit()

    @staticmethod
    def _video_call_read(lesson: Lesson) -> LessonVideoCallRead | None:
        if not all(
            (
                lesson.video_call_provider,
                lesson.video_call_external_id,
                lesson.video_call_join_url,
                lesson.video_call_created_at,
            )
        ):
            return None
        return LessonVideoCallRead(
            provider=lesson.video_call_provider,
            external_id=lesson.video_call_external_id,
            join_url=lesson.video_call_join_url,
            created_at=lesson.video_call_created_at,
        )
