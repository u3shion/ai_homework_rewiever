import uuid
from typing import Any

from fastapi import APIRouter, Query, Response, WebSocket, WebSocketDisconnect, status

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.db.session import AsyncSessionFactory
from app.realtime.boards import BoardParticipant, board_realtime_hub
from app.schemas.boards import (
    BoardCollectionCreate,
    BoardCreate,
    BoardDetails,
    BoardRead,
    BoardRevisionRead,
    BoardRevisionRestore,
    BoardStateUpdate,
    BoardUpdate,
)
from app.services.boards import BoardService
from app.services.identity import IdentityService

router = APIRouter()


async def _close_unauthorized(websocket: WebSocket, code: int) -> None:
    await websocket.close(code=code)


@router.post("", response_model=BoardDetails, status_code=status.HTTP_201_CREATED)
async def create_board(
    payload: BoardCollectionCreate,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    return await BoardService(db).create_collection(payload, actor)


@router.post(
    "/personal",
    response_model=BoardDetails,
    status_code=status.HTTP_201_CREATED,
)
async def create_personal_board(
    payload: BoardCreate,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    return await BoardService(db).create_personal(payload, actor)


@router.get("", response_model=list[BoardRead])
async def list_boards(
    actor: CurrentUser,
    db: DbSession,
    course_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    include_archived: bool = False,
) -> list[BoardRead]:
    return await BoardService(db).list_accessible(
        actor,
        course_id=course_id,
        student_id=student_id,
        include_archived=include_archived,
    )


@router.websocket("/{board_id}/live")
async def live_board(websocket: WebSocket, board_id: uuid.UUID) -> None:
    raw_token = websocket.cookies.get(settings.session_cookie_name)
    if not raw_token:
        await _close_unauthorized(websocket, 4401)
        return

    async with AsyncSessionFactory() as db:
        context = await IdentityService(db).get_auth_context(raw_token)
        if not context:
            await _close_unauthorized(websocket, 4401)
            return
        try:
            board = await BoardService(db).get_details(board_id, context.user)
        except ResourceNotFoundError:
            await _close_unauthorized(websocket, 4404)
            return
        except PermissionDeniedError:
            await _close_unauthorized(websocket, 4403)
            return

        connection_id = websocket.query_params.get("client_id") or str(uuid.uuid4())
        participant = BoardParticipant(
            connection_id=connection_id[:100],
            user_id=str(context.user.id),
            full_name=context.user.full_name,
            role=context.user.role.value,
        )
        await board_realtime_hub.connect(board_id, websocket, participant)
        await websocket.send_json(
            {
                "type": "ready",
                "connection_id": participant.connection_id,
                "board": board.model_dump(mode="json"),
                "participants": await board_realtime_hub.participants(board_id),
            }
        )

        try:
            while True:
                message: dict[str, Any] = await websocket.receive_json()
                message_type = message.get("type")
                if message_type == "ping":
                    await websocket.send_json(
                        {
                            "type": "presence",
                            "participants": await board_realtime_hub.participants(
                                board_id
                            ),
                        }
                    )
                    continue
                if message_type == "cursor":
                    await board_realtime_hub.broadcast(
                        board_id,
                        {
                            "type": "cursor",
                            "connection_id": participant.connection_id,
                            "pointer": message.get("pointer"),
                            "button": message.get("button"),
                        },
                        exclude_connection_id=participant.connection_id,
                    )
                    continue
                if message_type != "scene_update" or not isinstance(message.get("state"), dict):
                    await websocket.send_json(
                        {"type": "error", "message": "Unsupported board message"}
                    )
                    continue

                try:
                    updated = await BoardService(db).save_realtime_state(
                        board_id,
                        message["state"],
                        context.user,
                    )
                except (ConflictError, DomainValidationError) as exc:
                    await db.rollback()
                    await websocket.send_json({"type": "error", "message": str(exc)})
                    continue
                await board_realtime_hub.broadcast(
                    board_id,
                    {
                        "type": "scene_committed",
                        "connection_id": participant.connection_id,
                        "state_version": updated.state_version,
                        "updated_at": updated.updated_at.isoformat(),
                        "state": updated.state,
                    },
                )
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await board_realtime_hub.disconnect(board_id, participant.connection_id)


@router.get("/{board_id}", response_model=BoardDetails)
async def get_board(board_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> BoardDetails:
    return await BoardService(db).get_details(board_id, actor)


@router.patch("/{board_id}", response_model=BoardDetails)
async def update_board(
    board_id: uuid.UUID,
    payload: BoardUpdate,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    return await BoardService(db).update(board_id, payload, actor)


@router.put("/{board_id}/state", response_model=BoardDetails)
async def save_board_state(
    board_id: uuid.UUID,
    payload: BoardStateUpdate,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    updated = await BoardService(db).save_state(board_id, payload, actor)
    await board_realtime_hub.broadcast(
        board_id,
        {
            "type": "scene_committed",
            "connection_id": "http",
            "state_version": updated.state_version,
            "updated_at": updated.updated_at.isoformat(),
            "state": updated.state,
        },
    )
    return updated


@router.get("/{board_id}/revisions", response_model=list[BoardRevisionRead])
async def list_board_revisions(
    board_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[BoardRevisionRead]:
    return await BoardService(db).list_revisions(board_id, actor, limit=limit)


@router.post(
    "/{board_id}/revisions/{revision_id}/restore",
    response_model=BoardDetails,
)
async def restore_board_revision(
    board_id: uuid.UUID,
    revision_id: uuid.UUID,
    payload: BoardRevisionRestore,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    updated = await BoardService(db).restore_revision(board_id, revision_id, payload, actor)
    await board_realtime_hub.broadcast(
        board_id,
        {
            "type": "scene_committed",
            "connection_id": "restore",
            "state_version": updated.state_version,
            "updated_at": updated.updated_at.isoformat(),
            "state": updated.state,
        },
    )
    return updated


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_board(board_id: uuid.UUID, actor: CurrentUser, db: DbSession) -> Response:
    await BoardService(db).archive(board_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{board_id}/restore", response_model=BoardDetails)
async def restore_board(
    board_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> BoardDetails:
    return await BoardService(db).restore(board_id, actor)


@router.delete("/{board_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
async def delete_board_permanently(
    board_id: uuid.UUID,
    actor: CurrentUser,
    db: DbSession,
) -> Response:
    await BoardService(db).delete_permanently(board_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
