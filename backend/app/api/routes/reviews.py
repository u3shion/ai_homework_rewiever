import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.assignments import (
    CriterionScoreRead,
    CriterionScoreUpsert,
    ReviewCommentCreate,
    ReviewCommentRead,
    ReviewCommentUpdate,
    ReviewDetails,
    ReviewRead,
    ReviewUpdate,
)
from app.services.reviews import ReviewService

router = APIRouter()


@router.get("/{review_id}", response_model=ReviewDetails)
async def get_review(review_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> ReviewDetails:
    return await ReviewService(db).get_details(review_id, actor)


@router.patch("/{review_id}", response_model=ReviewRead)
async def update_review(
    review_id: uuid.UUID,
    payload: ReviewUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> ReviewRead:
    return await ReviewService(db).update(review_id, payload, actor)


@router.put("/{review_id}/criteria/{criterion_id}", response_model=CriterionScoreRead)
async def set_criterion_score(
    review_id: uuid.UUID,
    criterion_id: uuid.UUID,
    payload: CriterionScoreUpsert,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> CriterionScoreRead:
    return await ReviewService(db).set_score(review_id, criterion_id, payload, actor)


@router.post(
    "/{review_id}/comments",
    response_model=ReviewCommentRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_comment(
    review_id: uuid.UUID,
    payload: ReviewCommentCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> ReviewCommentRead:
    return await ReviewService(db).add_comment(review_id, payload, actor)


@router.patch("/{review_id}/comments/{comment_id}", response_model=ReviewCommentRead)
async def update_comment(
    review_id: uuid.UUID,
    comment_id: uuid.UUID,
    payload: ReviewCommentUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> ReviewCommentRead:
    return await ReviewService(db).update_comment(review_id, comment_id, payload, actor)


@router.post("/{review_id}/request-changes", response_model=ReviewRead)
async def request_changes(
    review_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> ReviewRead:
    return await ReviewService(db).request_changes(review_id, actor)


@router.post("/{review_id}/publish", response_model=ReviewRead)
async def publish_review(
    review_id: uuid.UUID, actor: TeacherOrAdminUser, db: DbSession
) -> ReviewRead:
    return await ReviewService(db).publish(review_id, actor)
