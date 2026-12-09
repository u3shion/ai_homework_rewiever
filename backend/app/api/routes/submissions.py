import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import Broker, CurrentUser, DbSession, Storage, TeacherOrAdminUser
from app.schemas.ai_reviews import AIReviewDraftRead
from app.schemas.assignments import (
    AnswerUpsert,
    AttachmentRead,
    ReviewDetails,
    ReviewRead,
    SubmissionAnswerRead,
    SubmissionFullDetails,
    SubmissionRead,
)
from app.schemas.jobs import BackgroundJobRead
from app.services.ai_reviews import SubmissionAIReviewService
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
    actor: CurrentUser,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File(description="File contents")],
    answer_id: Annotated[uuid.UUID | None, Form()] = None,
) -> AttachmentRead:
    return await SubmissionService(db, storage).upload_attachment(
        submission_id,
        answer_id=answer_id,
        original_filename=file.filename or "file",
        content_type=file.content_type or "application/octet-stream",
        file=file.file,
        actor=actor,
    )


@router.get("/{submission_id}/attachments/{attachment_id}/download")
async def download_attachment(
    submission_id: uuid.UUID,
    attachment_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    storage: Storage,
) -> StreamingResponse:
    attachment = await SubmissionService(db).get_attachment(submission_id, attachment_id, actor)
    encoded_filename = quote(attachment.original_filename)
    return StreamingResponse(
        storage.iter_object(attachment.object_key),
        media_type=attachment.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


@router.delete(
    "/{submission_id}/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_attachment(
    submission_id: uuid.UUID,
    attachment_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    storage: Storage,
) -> Response:
    await SubmissionService(db, storage).delete_attachment(submission_id, attachment_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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


@router.post(
    "/{submission_id}/ai-review",
    response_model=BackgroundJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def queue_ai_review(
    submission_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await SubmissionAIReviewService(db, broker).queue(submission_id, actor)


@router.get("/{submission_id}/ai-review", response_model=AIReviewDraftRead)
async def get_ai_review(
    submission_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> AIReviewDraftRead:
    return await SubmissionAIReviewService(db).get_for_view(submission_id, actor)


@router.post("/{submission_id}/ai-review/apply", response_model=ReviewDetails)
async def apply_ai_review(
    submission_id: uuid.UUID,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> ReviewDetails:
    return await SubmissionAIReviewService(db).apply(submission_id, actor)
