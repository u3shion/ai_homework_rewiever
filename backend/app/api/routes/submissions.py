import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.assignments import (
    AnswerUpsert,
    AttachmentMetadataCreate,
    AttachmentRead,
    ReviewDetails,
    ReviewRead,
    SubmissionAnswerRead,
    SubmissionFullDetails,
    SubmissionRead,
)
from app.services.reviews import ReviewService
from app.services.submissions import SubmissionService

router = APIRouter()


@router.get("/{submission_id}", response_model=SubmissionFullDetails)
async def get_submission(
    submission_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> SubmissionFullDetails:
    return await SubmissionService(db).get_details(submission_id, actor)


@router.put("/{submission_id}/answers/{item_id}", response_model=SubmissionAnswerRead)
async def upsert_answer(
    submission_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: AnswerUpsert,
    actor: CurrentUser,
    db: DbSession,
) -> SubmissionAnswerRead:
    return await SubmissionService(db).upsert_answer(submission_id, item_id, payload, actor)


@router.post(
    "/{submission_id}/attachments",
    response_model=AttachmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def register_attachment(
    submission_id: uuid.UUID,
    payload: AttachmentMetadataCreate,
    actor: CurrentUser,
    db: DbSession,
) -> AttachmentRead:
    return await SubmissionService(db).register_attachment(submission_id, payload, actor)


@router.post("/{submission_id}/submit", response_model=SubmissionRead)
async def submit(submission_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> SubmissionRead:
    return await SubmissionService(db).submit(submission_id, actor)


@router.post(
    "/{submission_id}/review",
    response_model=ReviewRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_review(
    submission_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> ReviewRead:
    return await ReviewService(db).create_or_get(submission_id, actor)


@router.get("/{submission_id}/review", response_model=ReviewDetails)
async def get_submission_review(
    submission_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> ReviewDetails:
    return await ReviewService(db).get_for_submission(submission_id, actor)
