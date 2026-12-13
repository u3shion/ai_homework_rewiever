import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import Course, CourseEnrollment, EnrollmentStatus
from app.models.boards import Board, BoardRevision, BoardStatus
from app.models.user import User, UserRole


class BoardRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, board_id: uuid.UUID, *, for_update: bool = False) -> Board | None:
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

    async def list_accessible(
        self,
        actor: User,
        *,
        course_id: uuid.UUID | None,
        student_id: uuid.UUID | None,
        include_archived: bool,
    ) -> list[Board]:
        if course_id is None and student_id is None:
            return []

        query = (
            select(Board)
            .join(Course, Course.id == Board.course_id)
            .join(
                CourseEnrollment,
                (CourseEnrollment.course_id == Board.course_id)
                & (CourseEnrollment.student_id == Board.student_id),
            )
        )
        if actor.role is UserRole.TEACHER:
            query = query.where(Course.teacher_id == actor.id)
        elif actor.role is UserRole.STUDENT:
            query = query.where(
                Board.student_id == actor.id,
                CourseEnrollment.status != EnrollmentStatus.REMOVED,
            )
        if course_id is not None:
            query = query.where(Board.course_id == course_id)
        if student_id is not None:
            query = query.where(Board.student_id == student_id)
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

    async def list_revisions(self, board_id: uuid.UUID, *, limit: int) -> list[BoardRevision]:
        result = await self.db.scalars(
            select(BoardRevision)
            .where(BoardRevision.board_id == board_id)
            .order_by(BoardRevision.version.desc())
            .limit(limit)
        )
        return list(result)

    async def list_revisions_with_authors(
        self, board_id: uuid.UUID, *, limit: int
    ) -> list[tuple[BoardRevision, str]]:
        rows = (
            await self.db.execute(
                select(BoardRevision, User.full_name)
                .join(User, User.id == BoardRevision.saved_by_id)
                .where(BoardRevision.board_id == board_id)
                .order_by(BoardRevision.version.desc())
                .limit(limit)
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def prune_revisions(self, board_id: uuid.UUID, *, keep: int) -> None:
        revisions = await self.list_revisions(board_id, limit=keep + 1000)
        for revision in revisions[keep:]:
            await self.db.delete(revision)
