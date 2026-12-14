import uuid
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession, Storage
from app.core.exceptions import DomainValidationError, EmailAlreadyExistsError
from app.repositories.identity import IdentityRepository
from app.schemas.user import ProfileUpdate, UserRead
from app.services.audit import add_audit_log
from app.services.identity import IdentityService
from app.services.uploads import prepare_upload

router = APIRouter()

AVATAR_CONTENT_TYPES = ["image/jpeg", "image/png", "image/webp"]
MAX_AVATAR_SIZE_BYTES = 5 * 1024 * 1024


@router.patch("/me", response_model=UserRead)
async def update_my_profile(
    payload: ProfileUpdate,
    user: CurrentUser,
    db: DbSession,
) -> UserRead:
    try:
        return await IdentityService(db).update_profile(user, payload)
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from exc


@router.post("/me/avatar", response_model=UserRead)
async def upload_my_avatar(
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File(description="Profile image")],
) -> UserRead:
    upload = await prepare_upload(
        file.file,
        original_filename=file.filename or "avatar",
        content_type=file.content_type or "application/octet-stream",
        allowed_content_types=AVATAR_CONTENT_TYPES,
    )
    if upload.size_bytes > MAX_AVATAR_SIZE_BYTES:
        raise DomainValidationError("The avatar must be no larger than 5 MB")

    object_key = f"users/{user.id}/avatars/{uuid.uuid4()}-{upload.safe_filename}"
    await storage.put_file(
        object_key,
        file.file,
        content_type=upload.content_type,
        checksum_sha256=upload.checksum_sha256,
    )
    previous_object_key = user.avatar_object_key
    user.avatar_object_key = object_key
    user.avatar_content_type = upload.content_type
    add_audit_log(
        db,
        actor_user_id=user.id,
        action="user.avatar_updated",
        target_type="user",
        target_id=str(user.id),
    )
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        await storage.delete_object(object_key)
        raise
    if previous_object_key and previous_object_key != object_key:
        try:
            await storage.delete_object(previous_object_key)
        except Exception:
            pass
    return user


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_avatar(
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
) -> Response:
    object_key = user.avatar_object_key
    user.avatar_object_key = None
    user.avatar_content_type = None
    add_audit_log(
        db,
        actor_user_id=user.id,
        action="user.avatar_deleted",
        target_type="user",
        target_id=str(user.id),
    )
    await db.commit()
    if object_key:
        try:
            await storage.delete_object(object_key)
        except Exception:
            pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{user_id}/avatar")
async def get_avatar(
    user_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
    storage: Storage,
) -> StreamingResponse:
    del current_user
    user = await IdentityRepository(db).get_user_by_id(user_id)
    if not user or not user.avatar_object_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found")
    return StreamingResponse(
        storage.iter_object(user.avatar_object_key),
        media_type=user.avatar_content_type or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
