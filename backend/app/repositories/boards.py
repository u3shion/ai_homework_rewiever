import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.boards import Board, BoardRevision, BoardStatus


class BoardRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(
        self, board_id: uuid.UUID, *, for_update: bool = False
    ) -> Board | None:
        query = select(Board).where(Board.id == board_id)
        if for_update:
            query = query.with_for_update()
        return await self.db.scalar(query)

    async def list_for_student_course(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        *,
        include_archived: bool,
    ) -> list[Board]:
        query = select(Board).where(
            Board.course_id == course_id,
            Board.student_id == student_id,
        )
        if not include_archived:
            query = query.where(Board.status == BoardStatus.ACTIVE)
        result = await self.db.scalars(query.order_by(Board.updated_at.desc()))
        return list(result)

    async def get_revision(
        self, board_id: uuid.UUID, revision_id: uuid.UUID
    ) -> BoardRevision | None:
        return await self.db.scalar(
            select(BoardRevision).where(
                BoardRevision.id == revision_id,
                BoardRevision.board_id == board_id,
            )
        )

    async def list_revisions(
        self, board_id: uuid.UUID, *, limit: int
    ) -> list[BoardRevision]:
        result = await self.db.scalars(
            select(BoardRevision)
            .where(BoardRevision.board_id == board_id)
            .order_by(BoardRevision.version.desc())
            .limit(limit)
        )
        return list(result)

    async def prune_revisions(self, board_id: uuid.UUID, *, keep: int) -> None:
        revisions = await self.list_revisions(board_id, limit=keep + 1000)
        for revision in revisions[keep:]:
            await self.db.delete(revision)
