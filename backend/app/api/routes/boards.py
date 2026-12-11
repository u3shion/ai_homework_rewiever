import uuid

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.boards import (
    BoardDetails,
    BoardRevisionRead,
    BoardRevisionRestore,
    BoardStateUpdate,
    BoardUpdate,
)
from app.services.boards import BoardService

router = APIRouter()


@router.get("/{board_id}", response_model=BoardDetails)
async def get_board(
    board_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> BoardDetails:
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
    return await BoardService(db).save_state(board_id, payload, actor)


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
    return await BoardService(db).restore_revision(
        board_id, revision_id, payload, actor
    )


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_board(
    board_id: uuid.UUID, actor: CurrentUser, db: DbSession
) -> Response:
    await BoardService(db).archive(board_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
