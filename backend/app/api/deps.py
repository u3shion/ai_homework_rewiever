from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.user import User, UserRole
from app.services.identity import AuthContext, IdentityService

DbSession = Annotated[AsyncSession, Depends(get_db)]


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
TeacherUser = Annotated[User, Depends(require_roles(UserRole.TEACHER))]
TeacherOrAdminUser = Annotated[User, Depends(require_roles(UserRole.TEACHER, UserRole.ADMIN))]
