import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.assignments import (
    AssignmentAuthoringDetails,
    AssignmentCreate,
    AssignmentDetails,
    AssignmentItemAuthorRead,
    AssignmentItemCreate,
    AssignmentItemUpdate,
    AssignmentListItem,
    AssignmentPublishRequest,
    AssignmentRead,
    AssignmentUpdate,
    CriterionAuthorRead,
    CriterionCreate,
    CriterionUpdate,
    SubmissionRead,
)
from app.schemas.auth import Message
from app.services.assignments import AssignmentService
from app.services.submissions import SubmissionService

router = APIRouter()


@router.post("", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    payload: AssignmentCreate, actor: TeacherOrAdminUser, db: DbSession
) -> AssignmentRead:
    return await AssignmentService(db).create(payload, actor)


@router.get("", response_model=list[AssignmentListItem])
async def list_assignments(actor: CurrentUser, db: DbSession) -> list[AssignmentListItem]:
    return await AssignmentService(db).list_for_user(actor)


@router.get("/{assignment_id}", response_model=AssignmentDetails)
async def get_assignment(
    assignment_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> AssignmentDetails:
    return await AssignmentService(db).get_details(assignment_id, actor)


@router.get("/{assignment_id}/authoring", response_model=AssignmentAuthoringDetails)
async def get_assignment_authoring(
    assignment_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> AssignmentAuthoringDetails:
    return await AssignmentService(db).get_authoring_details(assignment_id, actor)


@router.patch("/{assignment_id}", response_model=AssignmentRead)
async def update_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> AssignmentRead:
    return await AssignmentService(db).update(assignment_id, payload, actor)


@router.post(
    "/{assignment_id}/items",
    response_model=AssignmentItemAuthorRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_assignment_item(
    assignment_id: uuid.UUID,
    payload: AssignmentItemCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> AssignmentItemAuthorRead:
    return await AssignmentService(db).add_item(assignment_id, payload, actor)


@router.patch("/{assignment_id}/items/{item_id}", response_model=AssignmentItemAuthorRead)
async def update_assignment_item(
    assignment_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: AssignmentItemUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> AssignmentItemAuthorRead:
    return await AssignmentService(db).update_item(assignment_id, item_id, payload, actor)


@router.post(
    "/{assignment_id}/criteria",
    response_model=CriterionAuthorRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_criterion(
    assignment_id: uuid.UUID,
    payload: CriterionCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> CriterionAuthorRead:
    return await AssignmentService(db).add_criterion(assignment_id, payload, actor)


@router.patch("/{assignment_id}/criteria/{criterion_id}", response_model=CriterionAuthorRead)
async def update_criterion(
    assignment_id: uuid.UUID,
    criterion_id: uuid.UUID,
    payload: CriterionUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> CriterionAuthorRead:
    return await AssignmentService(db).update_criterion(assignment_id, criterion_id, payload, actor)


@router.put("/{assignment_id}/topics/{topic_id}", response_model=Message)
async def link_topic(
    assignment_id: uuid.UUID,
    topic_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Message:
    await AssignmentService(db).link_topic(assignment_id, topic_id, actor)
    return Message(message="Topic linked")


@router.delete("/{assignment_id}/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_topic(
    assignment_id: uuid.UUID,
    topic_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> Response:
    await AssignmentService(db).unlink_topic(assignment_id, topic_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{assignment_id}/publish", response_model=AssignmentRead)
async def publish_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentPublishRequest,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> AssignmentRead:
    return await AssignmentService(db).publish(assignment_id, payload, actor)


@router.post("/{assignment_id}/close", response_model=AssignmentRead)
async def close_assignment(
    assignment_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> AssignmentRead:
    return await AssignmentService(db).close(assignment_id, actor)


@router.post("/{assignment_id}/archive", response_model=AssignmentRead)
async def archive_assignment(
    assignment_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> AssignmentRead:
    return await AssignmentService(db).archive(assignment_id, actor)


@router.post(
    "/{assignment_id}/submissions",
    response_model=SubmissionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_submission(
    assignment_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> SubmissionRead:
    return await SubmissionService(db).create_draft(assignment_id, actor)


@router.get("/{assignment_id}/my-submissions", response_model=list[SubmissionRead])
async def list_my_submissions(
    assignment_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> list[SubmissionRead]:
    return await SubmissionService(db).list_my(assignment_id, actor)


@router.get("/{assignment_id}/submissions", response_model=list[SubmissionRead])
async def list_assignment_submissions(
    assignment_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> list[SubmissionRead]:
    return await SubmissionService(db).list_for_assignment(assignment_id, actor)
