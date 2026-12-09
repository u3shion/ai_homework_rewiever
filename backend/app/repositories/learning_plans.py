import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemStatus,
    LearningPlanStatus,
)


class LearningPlanRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, plan_id: uuid.UUID) -> LearningPlan | None:
        return await self.db.get(LearningPlan, plan_id)

    async def get_item(self, item_id: uuid.UUID) -> LearningPlanItem | None:
        return await self.db.get(LearningPlanItem, item_id)

    async def get_latest_draft(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> LearningPlan | None:
        return await self._get_latest(course_id, student_id, LearningPlanStatus.DRAFT)

    async def get_latest_published(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> LearningPlan | None:
        return await self._get_latest(course_id, student_id, LearningPlanStatus.PUBLISHED)

    async def _get_latest(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        status: LearningPlanStatus,
    ) -> LearningPlan | None:
        return await self.db.scalar(
            select(LearningPlan)
            .where(
                LearningPlan.course_id == course_id,
                LearningPlan.student_id == student_id,
                LearningPlan.status == status,
            )
            .order_by(LearningPlan.version.desc())
            .limit(1)
        )

    async def next_version(self, course_id: uuid.UUID, student_id: uuid.UUID) -> int:
        current = await self.db.scalar(
            select(func.max(LearningPlan.version)).where(
                LearningPlan.course_id == course_id,
                LearningPlan.student_id == student_id,
            )
        )
        return int(current or 0) + 1

    async def list_items(self, plan_id: uuid.UUID) -> list[LearningPlanItem]:
        result = await self.db.scalars(
            select(LearningPlanItem)
            .where(LearningPlanItem.plan_id == plan_id)
            .order_by(LearningPlanItem.position, LearningPlanItem.created_at)
        )
        return list(result)

    async def list_completed_titles(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[str]:
        result = await self.db.scalars(
            select(LearningPlanItem.title)
            .join(LearningPlan, LearningPlan.id == LearningPlanItem.plan_id)
            .where(
                LearningPlan.course_id == course_id,
                LearningPlan.student_id == student_id,
                LearningPlanItem.status == LearningPlanItemStatus.COMPLETED,
            )
            .distinct()
            .order_by(LearningPlanItem.title)
        )
        return list(result)

    async def archive_drafts(self, course_id: uuid.UUID, student_id: uuid.UUID) -> None:
        drafts = await self.db.scalars(
            select(LearningPlan).where(
                LearningPlan.course_id == course_id,
                LearningPlan.student_id == student_id,
                LearningPlan.status == LearningPlanStatus.DRAFT,
            )
        )
        for plan in drafts:
            plan.status = LearningPlanStatus.ARCHIVED

    async def archive_published(self, course_id: uuid.UUID, student_id: uuid.UUID) -> None:
        plans = await self.db.scalars(
            select(LearningPlan).where(
                LearningPlan.course_id == course_id,
                LearningPlan.student_id == student_id,
                LearningPlan.status == LearningPlanStatus.PUBLISHED,
            )
        )
        for plan in plans:
            plan.status = LearningPlanStatus.ARCHIVED
