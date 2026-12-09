import uuid

from fastapi import APIRouter

from app.api.deps import Broker, CurrentUser, DbSession
from app.schemas.jobs import BackgroundJobRead
from app.services.jobs import JobService

router = APIRouter()


@router.get("/{job_id}", response_model=BackgroundJobRead)
async def get_job(
    job_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    broker: Broker,
) -> BackgroundJobRead:
    return await JobService(db, broker).get_for_view(job_id, actor)
