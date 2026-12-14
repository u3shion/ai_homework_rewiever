import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import Course, CourseEnrollment, EnrollmentStatus
from app.models.boards import (
    Board,
    BoardRevision,
    BoardScope,
    BoardStatus,
    BoardStudent,
)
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
        query = (
            select(Board)
            .join(BoardStudent, BoardStudent.board_id == Board.id)
            .where(
                Board.course_id == course_id,
                Board.scope == BoardScope.SHARED,
                BoardStudent.student_id == student_id,
            )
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
        if actor.role is UserRole.STUDENT:
            personal_query = select(Board).where(
                Board.scope == BoardScope.PERSONAL,
                Board.student_id == actor.id,
            )
            shared_query = (
                select(Board)
                .join(Course, Course.id == Board.course_id)
                .join(BoardStudent, BoardStudent.board_id == Board.id)
                .join(
                    CourseEnrollment,
                    (CourseEnrollment.course_id == Board.course_id)
                    & (CourseEnrollment.student_id == BoardStudent.student_id),
                )
                .where(
                    Board.scope == BoardScope.SHARED,
                    BoardStudent.student_id == actor.id,
                    CourseEnrollment.status != EnrollmentStatus.REMOVED,
                )
            )
            if course_id is not None:
                personal_query = personal_query.where(Board.id.is_(None))
                shared_query = shared_query.where(Board.course_id == course_id)
            if student_id is not None and student_id != actor.id:
                personal_query = personal_query.where(Board.id.is_(None))
                shared_query = shared_query.where(Board.id.is_(None))
            if not include_archived:
                personal_query = personal_query.where(Board.status == BoardStatus.ACTIVE)
                shared_query = shared_query.where(Board.status == BoardStatus.ACTIVE)
            personal = list(await self.db.scalars(personal_query))
            shared = list(await self.db.scalars(shared_query))
            return sorted(
                {board.id: board for board in [*personal, *shared]}.values(),
                key=lambda board: board.updated_at,
                reverse=True,
            )

        query = select(Board)
        if actor.role is UserRole.TEACHER:
            query = query.join(Course, Course.id == Board.course_id).where(
                Board.scope == BoardScope.SHARED,
                Course.teacher_id == actor.id,
            )
        if course_id is not None:
            query = query.where(Board.course_id == course_id)
        if student_id is not None:
            query = query.join(BoardStudent, BoardStudent.board_id == Board.id)
            query = query.where(BoardStudent.student_id == student_id)
        if not include_archived:
            query = query.where(Board.status == BoardStatus.ACTIVE)
        result = await self.db.scalars(query.order_by(Board.updated_at.desc()))
        return list(result.unique())

    async def list_student_ids(self, board_id: uuid.UUID) -> list[uuid.UUID]:
        result = await self.db.scalars(
            select(BoardStudent.student_id)
            .where(BoardStudent.board_id == board_id)
            .order_by(BoardStudent.created_at, BoardStudent.student_id)
        )
        return list(result)

    async def list_student_ids_for_boards(
        self, board_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        if not board_ids:
            return {}
        rows = (
            await self.db.execute(
                select(BoardStudent.board_id, BoardStudent.student_id)
                .where(BoardStudent.board_id.in_(board_ids))
                .order_by(BoardStudent.created_at, BoardStudent.student_id)
            )
        ).all()
        result: dict[uuid.UUID, list[uuid.UUID]] = {board_id: [] for board_id in board_ids}
        for board_id, student_id in rows:
            result[board_id].append(student_id)
        return result

    async def course_titles(
        self, course_ids: set[uuid.UUID]
    ) -> dict[uuid.UUID, str]:
        if not course_ids:
            return {}
        rows = (
            await self.db.execute(
                select(Course.id, Course.title).where(Course.id.in_(course_ids))
            )
        ).all()
        return {course_id: title for course_id, title in rows}

    async def has_student_access(self, board_id: uuid.UUID, student_id: uuid.UUID) -> bool:
        return (
            await self.db.scalar(
                select(BoardStudent.board_id).where(
                    BoardStudent.board_id == board_id,
                    BoardStudent.student_id == student_id,
                )
            )
        ) is not None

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
