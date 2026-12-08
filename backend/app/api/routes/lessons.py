import uuid
from datetime import datetime

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.academic import (
    AttendanceUpdate,
    LessonDetails,
    LessonPlanItemCreate,
    LessonPlanItemRead,
    LessonPlanItemUpdate,
    LessonRead,
    LessonTopicLink,
    LessonUpdate,
)
from app.schemas.auth import Message
from app.services.teaching import TeachingService

router = APIRouter()


@router.get("", response_model=list[LessonRead])
async def list_lessons(
    actor: CurrentUser,
    db: DbSession,
    starts_from: datetime | None = None,
    starts_to: datetime | None = None,
) -> list[LessonRead]:
    return await TeachingService(db).list_lessons(
        actor, starts_from=starts_from, starts_to=starts_to
    )


@router.get("/{lesson_id}", response_model=LessonDetails)
async def get_lesson(lesson_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> LessonDetails:
    return await TeachingService(db).get_lesson_details(lesson_id, actor)


@router.patch("/{lesson_id}", response_model=LessonRead)
async def update_lesson(
    lesson_id: uuid.UUID,
    payload: LessonUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonRead:
    return await TeachingService(db).update_lesson(lesson_id, payload, actor)


@router.post("/{lesson_id}/start", response_model=LessonRead)
async def start_lesson(
    lesson_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> LessonRead:
    return await TeachingService(db).start_lesson(lesson_id, actor)


@router.post("/{lesson_id}/complete", response_model=LessonRead)
async def complete_lesson(
    lesson_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> LessonRead:
    return await TeachingService(db).complete_lesson(lesson_id, actor)


@router.post("/{lesson_id}/cancel", response_model=LessonRead)
async def cancel_lesson(
    lesson_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> LessonRead:
    return await TeachingService(db).cancel_lesson(lesson_id, actor)


@router.post(
    "/{lesson_id}/plan-items",
    response_model=LessonPlanItemRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_plan_item(
    lesson_id: uuid.UUID,
    payload: LessonPlanItemCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonPlanItemRead:
    return await TeachingService(db).add_plan_item(lesson_id, payload, actor)


@router.patch("/{lesson_id}/plan-items/{item_id}", response_model=LessonPlanItemRead)
async def update_plan_item(
    lesson_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: LessonPlanItemUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonPlanItemRead:
    return await TeachingService(db).update_plan_item(lesson_id, item_id, payload, actor)


@router.put("/{lesson_id}/topics/{topic_id}", response_model=Message)
async def link_topic(
    lesson_id: uuid.UUID,
    topic_id: uuid.UUID,
    payload: LessonTopicLink,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await TeachingService(db).link_topic(lesson_id, topic_id, payload.goal, actor)
    return Message(message="Topic linked")


@router.delete("/{lesson_id}/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_topic(
    lesson_id: uuid.UUID,
    topic_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Response:
    await TeachingService(db).unlink_topic(lesson_id, topic_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{lesson_id}/participants/{user_id}/attendance", response_model=Message)
async def update_attendance(
    lesson_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: AttendanceUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await TeachingService(db).update_attendance(
        lesson_id, user_id, payload.attendance_status, actor
    )
    return Message(message="Attendance updated")
