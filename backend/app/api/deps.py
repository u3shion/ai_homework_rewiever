from collections.abc import Callable, Coroutine
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.queue.redis import RedisJobBroker
from app.services.identity import AuthContext, IdentityService
from app.storage.base import ObjectStorage
from app.storage.s3 import S3ObjectStorage
from app.video_calls.base import VideoCallGateway
from app.video_calls.livekit import LiveKitVideoCallGateway

DbSession = Annotated[AsyncSession, Depends(get_db)]


@lru_cache
def get_object_storage() -> ObjectStorage:
    return S3ObjectStorage.from_settings(settings)


Storage = Annotated[ObjectStorage, Depends(get_object_storage)]


@lru_cache
def get_job_broker() -> JobBroker:
    return RedisJobBroker(settings.redis_url, settings.job_queue_name)


async def close_job_broker() -> None:
    if get_job_broker.cache_info().currsize:
        await get_job_broker().close()
        get_job_broker.cache_clear()


Broker = Annotated[JobBroker, Depends(get_job_broker)]


@lru_cache
def get_video_call_gateway() -> VideoCallGateway:
    return LiveKitVideoCallGateway.from_settings(settings)


VideoCalls = Annotated[VideoCallGateway, Depends(get_video_call_gateway)]


async def get_auth_context(request: Request, db: DbSession) -> AuthContext:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    context = await IdentityService(db).get_auth_context(raw_token)
    if not context:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return context


CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]


async def get_current_user(context: CurrentAuth) -> User:
    return context.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(
    *allowed_roles: UserRole,
) -> Callable[..., Coroutine[Any, Any, User]]:
    async def dependency(user: CurrentUser) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
StudentUser = Annotated[User, Depends(require_roles(UserRole.STUDENT))]
TeacherUser = Annotated[User, Depends(require_roles(UserRole.TEACHER))]
TeacherOrAdminUser = Annotated[User, Depends(require_roles(UserRole.TEACHER, UserRole.ADMIN))]
