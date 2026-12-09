import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_review.base import AI_REVIEW_VERSION
from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.models.ai_reviews import AIReviewStatus
from app.models.assignments import (
    CriterionScore,
    Review,
    ReviewComment,
    ReviewCommentSource,
    ReviewCommentStatus,
    ReviewStatus,
    SubmissionStatus,
)
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.user import User
from app.queue.base import JobBroker
from app.repositories.ai_reviews import AIReviewRepository
from app.repositories.assignments import AssignmentRepository
from app.repositories.jobs import JobRepository
from app.schemas.ai_reviews import (
    AIReviewCriterionAssessmentRead,
    AIReviewDraftRead,
    AIReviewFindingRead,
)
from app.schemas.assignments import ReviewDetails
from app.services.assignment_access import AssignmentAccess
from app.services.audit import add_audit_log
from app.services.reviews import ReviewService


class SubmissionAIReviewService:
    def __init__(self, db: AsyncSession, broker: JobBroker | None = None) -> None:
        self.db = db
        self.broker = broker
        self.access = AssignmentAccess(db)
        self.assignment_repo = AssignmentRepository(db)
        self.ai_review_repo = AIReviewRepository(db)
        self.job_repo = JobRepository(db)

    async def queue(self, submission_id: uuid.UUID, actor: User) -> BackgroundJob:
        if self.broker is None:
            raise RuntimeError("A job broker is required to queue an AI review")
        submission, assignment = await self.access.require_manage_submission(
            submission_id, actor
        )
        if submission.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError("Only a submitted attempt can be analyzed")
        criteria = await self.assignment_repo.list_criteria(assignment.id)
        if not criteria:
            raise ConflictError("AI review requires at least one rubric criterion")
        key = f"analyze-submission:{submission.id}:{AI_REVIEW_VERSION}"
        job = await self.job_repo.get_by_deduplication_key(key)
        if job and job.status is not JobStatus.FAILED:
            if job.status is JobStatus.QUEUED:
                await self.broker.enqueue(job.id)
            return job
        now = datetime.now(UTC)
        if job:
            job.status = JobStatus.QUEUED
            job.result = None
            job.attempts = 0
            job.last_error = None
            job.available_at = now
            job.started_at = None
            job.finished_at = None
            job.created_by_id = actor.id
        else:
            job = BackgroundJob(
                kind=JobKind.ANALYZE_SUBMISSION,
                payload={"submission_id": str(submission.id)},
                deduplication_key=key,
                created_by_id=actor.id,
                available_at=now,
            )
            self.db.add(job)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="submission.ai_review_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={"submission_id": str(submission.id)},
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job

    async def get_for_view(
        self, submission_id: uuid.UUID, actor: User
    ) -> AIReviewDraftRead:
        await self.access.require_manage_submission(submission_id, actor)
        draft = await self.ai_review_repo.get_by_submission(submission_id)
        if not draft:
            raise ResourceNotFoundError("AI review draft not found")
        assessments = await self.ai_review_repo.list_assessments(draft.id)
        findings = await self.ai_review_repo.list_findings(draft.id)
        return AIReviewDraftRead(
            id=draft.id,
            submission_id=draft.submission_id,
            provider=draft.provider,
            model_name=draft.model_name,
            prompt_version=draft.prompt_version,
            status=draft.status,
            suggested_total_score=draft.suggested_total_score,
            summary=draft.summary,
            strengths=draft.strengths,
            criterion_assessments=[
                AIReviewCriterionAssessmentRead.model_validate(item)
                for item in assessments
            ],
            findings=[AIReviewFindingRead.model_validate(item) for item in findings],
            recommendations=draft.recommendations,
            limitations=draft.limitations,
            applied_at=draft.applied_at,
            applied_by_id=draft.applied_by_id,
            applied_review_id=draft.applied_review_id,
            created_at=draft.created_at,
            updated_at=draft.updated_at,
        )

    async def apply(self, submission_id: uuid.UUID, actor: User) -> ReviewDetails:
        submission, _ = await self.access.require_manage_submission(submission_id, actor)
        if submission.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError("Only a submitted attempt can be reviewed")
        draft = await self.ai_review_repo.get_by_submission(submission.id)
        if not draft:
            raise ResourceNotFoundError("AI review draft not found")
        if draft.status is AIReviewStatus.APPLIED:
            if not draft.applied_review_id:
                raise ConflictError("Applied AI review has no linked manual review")
            return await ReviewService(self.db).get_details(draft.applied_review_id, actor)

        review = await ReviewService(self.db).create_or_get(submission.id, actor)
        if review.status is not ReviewStatus.DRAFT:
            raise ConflictError("AI draft can only be applied to an editable review")
        if not review.summary:
            review.summary = draft.summary
        assessments = await self.ai_review_repo.list_assessments(draft.id)
        for item in assessments:
            if item.suggested_score is None:
                continue
            existing = await self.db.get(CriterionScore, (review.id, item.criterion_id))
            if existing is None:
                self.db.add(
                    CriterionScore(
                        review_id=review.id,
                        criterion_id=item.criterion_id,
                        score=item.suggested_score,
                        comment=item.rationale,
                    )
                )
        findings = await self.ai_review_repo.list_findings(draft.id)
        for item in findings:
            self.db.add(
                ReviewComment(
                    review_id=review.id,
                    item_id=item.item_id,
                    answer_id=item.answer_id,
                    author_user_id=None,
                    source=ReviewCommentSource.AI,
                    kind=item.kind,
                    status=ReviewCommentStatus.DRAFT,
                    body=item.body,
                    anchor={
                        "ai_review_id": str(draft.id),
                        "evidence": item.evidence,
                        "confidence": item.confidence,
                    },
                )
            )
        draft.status = AIReviewStatus.APPLIED
        draft.applied_at = datetime.now(UTC)
        draft.applied_by_id = actor.id
        draft.applied_review_id = review.id
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="submission.ai_review_applied",
            target_type="ai_review_draft",
            target_id=str(draft.id),
            details={"submission_id": str(submission.id), "review_id": str(review.id)},
        )
        await self.db.flush()
        await self._recalculate_total(review)
        await self.db.commit()
        await self.db.refresh(review)
        return await ReviewService(self.db).get_details(review.id, actor)

    async def _recalculate_total(self, review: Review) -> None:
        scores = await self.assignment_repo.list_scores(review.id)
        review.total_score = sum((item.score for item in scores), Decimal("0"))
        await self.db.flush()
