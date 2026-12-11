import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import Broker, CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.jobs import BackgroundJobRead
from app.schemas.learning_plans import (
    LearningPlanItemCreate,
    LearningPlanItemRead,
    LearningPlanItemStatusUpdate,
    LearningPlanItemUpdate,
    LearningPlanRead,
    LearningPlanUpdate,
)
from app.services.learning_plans import LearningPlanService
from app.services.practice_assignments import PracticeAssignmentService

router = APIRouter()


@router.get("/{plan_id}", response_model=LearningPlanRead)
async def get_learning_plan(
    plan_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> LearningPlanRead:
    return await LearningPlanService(db).get_by_id(plan_id, actor)


@router.patch("/{plan_id}", response_model=LearningPlanRead)
async def update_learning_plan(
    plan_id: uuid.UUID,
    payload: LearningPlanUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LearningPlanRead:
    return await LearningPlanService(db).update_plan(plan_id, payload, actor)


@router.post(
    "/{plan_id}/items",
    response_model=LearningPlanItemRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_learning_plan_item(
    plan_id: uuid.UUID,
    payload: LearningPlanItemCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LearningPlanItemRead:
    return await LearningPlanService(db).add_item(plan_id, payload, actor)


@router.patch("/{plan_id}/items/{item_id}", response_model=LearningPlanItemRead)
async def update_learning_plan_item(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: LearningPlanItemUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LearningPlanItemRead:
    return await LearningPlanService(db).update_item(plan_id, item_id, payload, actor)


@router.delete(
    "/{plan_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_learning_plan_item(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Response:
    await LearningPlanService(db).delete_item(plan_id, item_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{plan_id}/publish", response_model=LearningPlanRead)
async def publish_learning_plan(
    plan_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> LearningPlanRead:
    return await LearningPlanService(db).publish(plan_id, actor)


@router.put(
    "/{plan_id}/items/{item_id}/status",
    response_model=LearningPlanItemRead,
)
async def update_learning_plan_item_status(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: LearningPlanItemStatusUpdate,
    actor: CurrentUser,
    db: DbSession,
) -> LearningPlanItemRead:
    return await LearningPlanService(db).set_item_status(plan_id, item_id, payload, actor)


@router.post(
    "/{plan_id}/items/{item_id}/generate-assignment",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_practice_assignment(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await PracticeAssignmentService(db, broker).queue_generation(
        plan_id, item_id, actor
    )
