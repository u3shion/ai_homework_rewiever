import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.academic import (
    CourseCreate,
    CourseRead,
    CourseStudentRead,
    CourseUpdate,
    LessonCreate,
    LessonRead,
)
from app.schemas.auth import Message
from app.services.teaching import TeachingService

router = APIRouter()


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
async def create_course(
    payload: CourseCreate, actor: TeacherOrAdminUser, db: DbSession
) -> CourseRead:
    return await TeachingService(db).create_course(payload, actor)


@router.get("", response_model=list[CourseRead])
async def list_courses(actor: CurrentUser, db: DbSession) -> list[CourseRead]:
    return await TeachingService(db).list_courses(actor)


@router.get("/{course_id}", response_model=CourseRead)
async def get_course(course_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> CourseRead:
    return await TeachingService(db).get_course_for_view(course_id, actor)


@router.patch("/{course_id}", response_model=CourseRead)
async def update_course(
    course_id: uuid.UUID,
    payload: CourseUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> CourseRead:
    return await TeachingService(db).update_course(course_id, payload, actor)


@router.get("/{course_id}/students", response_model=list[CourseStudentRead])
async def list_course_students(
    course_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> list[CourseStudentRead]:
    return await TeachingService(db).list_course_students(course_id, actor)


@router.post(
    "/{course_id}/students/{student_id}",
    response_model=Message,
    status_code=status.HTTP_201_CREATED,
)
async def enroll_student(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await TeachingService(db).enroll_student(course_id, student_id, actor)
    return Message(message="Student enrolled")


@router.delete(
    "/{course_id}/students/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_student(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Response:
    await TeachingService(db).remove_student(course_id, student_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{course_id}/lessons",
    response_model=LessonRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_lesson(
    course_id: uuid.UUID,
    payload: LessonCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LessonRead:
    return await TeachingService(db).create_lesson(course_id, payload, actor)


@router.get("/{course_id}/lessons", response_model=list[LessonRead])
async def list_course_lessons(
    course_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> list[LessonRead]:
    return await TeachingService(db).list_course_lessons(course_id, actor)
