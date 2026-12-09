import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_reviews import (
    AIReviewCriterionAssessment,
    AIReviewDraft,
    AIReviewFinding,
)
from app.models.assignments import RubricCriterion


class AIReviewRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, ai_review_id: uuid.UUID) -> AIReviewDraft | None:
        return await self.db.get(AIReviewDraft, ai_review_id)

    async def get_by_submission(self, submission_id: uuid.UUID) -> AIReviewDraft | None:
        return await self.db.scalar(
            select(AIReviewDraft).where(AIReviewDraft.submission_id == submission_id)
        )

    async def list_assessments(
        self, ai_review_id: uuid.UUID
    ) -> list[AIReviewCriterionAssessment]:
        result = await self.db.scalars(
            select(AIReviewCriterionAssessment)
            .join(
                RubricCriterion,
                RubricCriterion.id == AIReviewCriterionAssessment.criterion_id,
            )
            .where(AIReviewCriterionAssessment.ai_review_id == ai_review_id)
            .order_by(RubricCriterion.position, RubricCriterion.created_at)
        )
        return list(result)

    async def list_findings(self, ai_review_id: uuid.UUID) -> list[AIReviewFinding]:
        result = await self.db.scalars(
            select(AIReviewFinding)
            .where(AIReviewFinding.ai_review_id == ai_review_id)
            .order_by(AIReviewFinding.created_at, AIReviewFinding.id)
        )
        return list(result)

    async def replace_children(
        self,
        ai_review_id: uuid.UUID,
        assessments: list[AIReviewCriterionAssessment],
        findings: list[AIReviewFinding],
    ) -> None:
        await self.db.execute(
            delete(AIReviewCriterionAssessment).where(
                AIReviewCriterionAssessment.ai_review_id == ai_review_id
            )
        )
        await self.db.execute(
            delete(AIReviewFinding).where(AIReviewFinding.ai_review_id == ai_review_id)
        )
        self.db.add_all([*assessments, *findings])
