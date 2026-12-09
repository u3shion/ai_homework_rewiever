import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.jobs import BackgroundJob, JobStatus


class JobRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, job_id: uuid.UUID, *, for_update: bool = False) -> BackgroundJob | None:
        query = select(BackgroundJob).where(BackgroundJob.id == job_id)
        if for_update:
            query = query.with_for_update()
        return await self.db.scalar(query)

    async def get_by_deduplication_key(self, key: str) -> BackgroundJob | None:
        return await self.db.scalar(
            select(BackgroundJob).where(BackgroundJob.deduplication_key == key)
        )

    async def list_queued_ids(self) -> list[uuid.UUID]:
        result = await self.db.scalars(
            select(BackgroundJob.id)
            .where(BackgroundJob.status == JobStatus.QUEUED)
            .order_by(BackgroundJob.created_at)
        )
        return list(result)
