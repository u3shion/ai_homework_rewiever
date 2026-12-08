import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import AdminUser, DbSession
from app.core.exceptions import EmailAlreadyExistsError, RelationshipError
from app.models.user import UserRole
from app.repositories.identity import IdentityRepository
from app.schemas.auth import Message
from app.schemas.user import (
    StudentTeacherLinkCreate,
    UserCreate,
    UserList,
    UserRead,
    UserUpdate,
)
from app.services.identity import IdentityService

router = APIRouter()


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate, admin: AdminUser, db: DbSession) -> UserRead:
    try:
        return await IdentityService(db).create_user(payload, actor_user_id=admin.id)
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered"
        ) from exc


@router.get("/users", response_model=UserList)
async def list_users(
    admin: AdminUser,
    db: DbSession,
    role: UserRole | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> UserList:
    del admin
    users, total = await IdentityRepository(db).list_users(role=role, offset=offset, limit=limit)
    return UserList(items=users, total=total)


@router.get("/users/{user_id}", response_model=UserRead)
async def get_user(user_id: uuid.UUID, admin: AdminUser, db: DbSession) -> UserRead:
    del admin
    user = await IdentityRepository(db).get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.patch("/users/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    admin: AdminUser,
    db: DbSession,
) -> UserRead:
    user = await IdentityRepository(db).get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An administrator cannot deactivate their own account",
        )
    return await IdentityService(db).update_user(user, payload, actor_user_id=admin.id)


@router.post(
    "/teacher-student-links",
    response_model=Message,
    status_code=status.HTTP_201_CREATED,
)
async def link_teacher_student(
    payload: StudentTeacherLinkCreate, admin: AdminUser, db: DbSession
) -> Message:
    try:
        await IdentityService(db).link_teacher_student(
            payload.teacher_id, payload.student_id, actor_user_id=admin.id
        )
    except RelationshipError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Message(message="Teacher and student linked")


@router.delete(
    "/teacher-student-links/{teacher_id}/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_teacher_student(
    teacher_id: uuid.UUID,
    student_id: uuid.UUID,
    admin: AdminUser,
    db: DbSession,
) -> Response:
    deleted = await IdentityService(db).unlink_teacher_student(
        teacher_id, student_id, actor_user_id=admin.id
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
