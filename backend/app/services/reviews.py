import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.assignments import (
    AssignmentStatus,
    CriterionScore,
    RecipientStatus,
    Review,
    ReviewComment,
    ReviewCommentSource,
    ReviewCommentStatus,
    ReviewStatus,
    SubmissionStatus,
)
from app.models.user import User, UserRole
from app.repositories.assignments import AssignmentRepository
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
from app.services.assignment_access import AssignmentAccess
from app.services.audit import add_audit_log


class ReviewService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AssignmentRepository(db)
        self.access = AssignmentAccess(db)

    async def create_or_get(self, submission_id: uuid.UUID, actor: User) -> Review:
        submission, assignment = await self.access.require_manage_submission(submission_id, actor)
        if submission.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError("Only a submitted attempt can be reviewed")
        existing = await self.repo.get_review_by_submission(submission.id)
        if existing:
            return existing
        review = Review(submission_id=submission.id, reviewer_id=actor.id)
        self.db.add(review)
        recipient = await self.repo.get_recipient(assignment.id, submission.student_id)
        if not recipient:
            raise ResourceNotFoundError("Assignment recipient not found")
        recipient.status = RecipientStatus.IN_REVIEW
        recipient.last_activity_at = datetime.now(UTC)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="review.created",
            target_type="review",
            target_id=str(review.id),
            details={"submission_id": str(submission.id)},
        )
        await self.db.commit()
        return review

    async def get_details(self, review_id: uuid.UUID, actor: User) -> ReviewDetails:
        review = await self.access.get_review(review_id)
        submission, _ = await self.access.require_view_submission(review.submission_id, actor)
        if actor.role is UserRole.STUDENT and (
            submission.student_id != actor.id or review.status is not ReviewStatus.PUBLISHED
        ):
            raise PermissionDeniedError("Review has not been published")
        scores = await self.repo.list_scores(review.id)
        comments = await self.repo.list_comments(review.id)
        if actor.role is UserRole.STUDENT:
            comments = [item for item in comments if item.status is ReviewCommentStatus.ACCEPTED]
        return ReviewDetails(
            **ReviewRead.model_validate(review).model_dump(),
            scores=[CriterionScoreRead.model_validate(item) for item in scores],
            comments=[ReviewCommentRead.model_validate(item) for item in comments],
        )

    async def get_for_submission(self, submission_id: uuid.UUID, actor: User) -> ReviewDetails:
        await self.access.require_view_submission(submission_id, actor)
        review = await self.repo.get_review_by_submission(submission_id)
        if not review:
            raise ResourceNotFoundError("Review not found")
        return await self.get_details(review.id, actor)

    async def update(self, review_id: uuid.UUID, payload: ReviewUpdate, actor: User) -> Review:
        review, _, _ = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(review, field, value)
        await self.db.flush()
        await self.db.refresh(review)
        await self.db.commit()
        return review

    async def set_score(
        self,
        review_id: uuid.UUID,
        criterion_id: uuid.UUID,
        payload: CriterionScoreUpsert,
        actor: User,
    ) -> CriterionScore:
        review, _, assignment = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        criterion = await self.repo.get_criterion(criterion_id)
        if not criterion or criterion.assignment_id != assignment.id:
            raise ResourceNotFoundError("Rubric criterion not found")
        if payload.score > criterion.max_score:
            raise DomainValidationError("Criterion score cannot exceed its maximum")
        score = await self.db.get(CriterionScore, (review.id, criterion.id))
        if score:
            score.score = payload.score
            score.comment = payload.comment
        else:
            score = CriterionScore(
                review_id=review.id,
                criterion_id=criterion.id,
                score=payload.score,
                comment=payload.comment,
            )
            self.db.add(score)
        await self.db.flush()
        await self._recalculate_total(review)
        await self.db.commit()
        return score

    async def add_comment(
        self, review_id: uuid.UUID, payload: ReviewCommentCreate, actor: User
    ) -> ReviewComment:
        review, submission, assignment = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        if payload.item_id:
            item = await self.repo.get_item(payload.item_id)
            if not item or item.assignment_id != assignment.id:
                raise DomainValidationError("Comment item must belong to this assignment")
        if payload.answer_id:
            answer = await self.repo.get_answer_by_id(payload.answer_id)
            if not answer or answer.submission_id != submission.id:
                raise DomainValidationError("Comment answer must belong to this submission")
        comment = ReviewComment(
            review_id=review.id,
            item_id=payload.item_id,
            answer_id=payload.answer_id,
            author_user_id=actor.id,
            source=ReviewCommentSource.TEACHER,
            kind=payload.kind,
            status=ReviewCommentStatus.ACCEPTED,
            body=payload.body.strip(),
            anchor=payload.anchor,
        )
        self.db.add(comment)
        await self.db.flush()
        await self.db.commit()
        return comment

    async def update_comment(
        self,
        review_id: uuid.UUID,
        comment_id: uuid.UUID,
        payload: ReviewCommentUpdate,
        actor: User,
    ) -> ReviewComment:
        review, _, _ = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        comment = await self.repo.get_comment(comment_id)
        if not comment or comment.review_id != review.id:
            raise ResourceNotFoundError("Review comment not found")
        updates = payload.model_dump(exclude_unset=True)
        if "body" in updates:
            updates["body"] = updates["body"].strip()
        for field, value in updates.items():
            setattr(comment, field, value)
        await self.db.flush()
        await self.db.refresh(comment)
        await self.db.commit()
        return comment

    async def request_changes(self, review_id: uuid.UUID, actor: User) -> Review:
        review, submission, assignment = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        if submission.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError("Only submitted work can be returned for changes")
        recipient = await self.repo.get_recipient(assignment.id, submission.student_id)
        if not recipient:
            raise ResourceNotFoundError("Assignment recipient not found")
        review.status = ReviewStatus.CHANGES_REQUESTED
        submission.status = SubmissionStatus.DRAFT
        submission.submitted_at = None
        recipient.status = RecipientStatus.CHANGES_REQUESTED
        recipient.last_activity_at = datetime.now(UTC)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="review.changes_requested",
            target_type="review",
            target_id=str(review.id),
        )
        await self.db.flush()
        await self.db.refresh(review)
        await self.db.commit()
        return review

    async def publish(self, review_id: uuid.UUID, actor: User) -> Review:
        review, submission, assignment = await self.access.require_manage_review(review_id, actor)
        self._require_editable(review)
        if submission.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError("Only submitted work can be graded")
        criteria = await self.repo.list_criteria(assignment.id)
        scores = await self.repo.list_scores(review.id)
        scored_ids = {score.criterion_id for score in scores}
        if any(criterion.id not in scored_ids for criterion in criteria):
            raise ConflictError("Every rubric criterion must be scored")
        await self._recalculate_total(review)
        if review.total_score > assignment.max_score:
            raise ConflictError("Review total cannot exceed assignment max_score")
        recipient = await self.repo.get_recipient(assignment.id, submission.student_id)
        if not recipient:
            raise ResourceNotFoundError("Assignment recipient not found")
        now = datetime.now(UTC)
        review.status = ReviewStatus.PUBLISHED
        review.published_at = now
        recipient.status = RecipientStatus.GRADED
        recipient.completed_at = now
        recipient.last_activity_at = now
        recipients = await self.repo.list_recipients(assignment.id)
        if recipients and all(
            item.status is RecipientStatus.GRADED for item, _ in recipients
        ):
            assignment.status = AssignmentStatus.ARCHIVED
            assignment.closed_at = assignment.closed_at or now
            add_audit_log(
                self.db,
                actor_user_id=actor.id,
                action="assignment.archived",
                target_type="assignment",
                target_id=str(assignment.id),
                details={"reason": "all_recipients_graded"},
            )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="review.published",
            target_type="review",
            target_id=str(review.id),
            details={"total_score": str(review.total_score)},
        )
        await self.db.flush()
        await self.db.refresh(review)
        await self.db.commit()
        return review

    async def _recalculate_total(self, review: Review) -> None:
        scores = await self.repo.list_scores(review.id)
        review.total_score = sum((score.score for score in scores), Decimal("0"))
        await self.db.flush()

    @staticmethod
    def _require_editable(review: Review) -> None:
        if review.status is ReviewStatus.PUBLISHED:
            raise ConflictError("A published review is immutable")
