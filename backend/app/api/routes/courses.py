import uuid

from fastapi import APIRouter, Query, Response, status

from app.api.deps import Broker, CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.academic import (
    CourseCreate,
    CourseRead,
    CourseStudentRead,
    CourseUpdate,
    LessonCreate,
    LessonRead,
)
from app.schemas.assignments import CourseCriterionCreate, CourseCriterionRead
from app.schemas.auth import Message
from app.schemas.boards import BoardCreate, BoardDetails, BoardRead
from app.schemas.jobs import BackgroundJobRead
from app.schemas.learning_plans import LearningPlanRead
from app.schemas.mastery import StudentMasteryProfileRead
from app.services.assignments import AssignmentService
from app.services.boards import BoardService
from app.services.learning_plans import LearningPlanService
from app.services.mastery import MasteryService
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


@router.get("/{course_id}/criteria", response_model=list[CourseCriterionRead])
async def list_course_criteria(
    course_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    query: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=5, ge=1, le=20),
) -> list[CourseCriterionRead]:
    return await AssignmentService(db).list_course_criteria(
        course_id,
        actor,
        query=query,
        limit=limit,
    )


@router.post(
    "/{course_id}/criteria",
    response_model=CourseCriterionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_course_criterion(
    course_id: uuid.UUID,
    payload: CourseCriterionCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> CourseCriterionRead:
    return await AssignmentService(db).create_course_criterion(course_id, payload, actor)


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


@router.get(
    "/{course_id}/students/{student_id}/mastery",
    response_model=StudentMasteryProfileRead,
)
async def get_student_mastery(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> StudentMasteryProfileRead:
    return await MasteryService(db).get_student_profile(course_id, student_id, actor)


@router.post(
    "/{course_id}/students/{student_id}/learning-plan/generate",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_student_learning_plan(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await LearningPlanService(db, broker).queue_generation(
        course_id, student_id, actor
    )


@router.get(
    "/{course_id}/students/{student_id}/learning-plan",
    response_model=LearningPlanRead,
)
async def get_current_student_learning_plan(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> LearningPlanRead:
    return await LearningPlanService(db).get_current(course_id, student_id, actor)


@router.post(
    "/{course_id}/students/{student_id}/boards",
    response_model=BoardDetails,
    status_code=status.HTTP_201_CREATED,
)
async def create_student_board(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    payload: BoardCreate,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    return await BoardService(db).create(course_id, student_id, payload, actor)


@router.get(
    "/{course_id}/students/{student_id}/boards",
    response_model=list[BoardRead],
)
async def list_student_boards(
    course_id: uuid.UUID,
    student_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    include_archived: bool = False,
) -> list[BoardRead]:
    return await BoardService(db).list_for_student_course(
        course_id,
        student_id,
        actor,
        include_archived=include_archived,
    )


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
