import json
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import EnrollmentStatus
from app.models.boards import (
    Board,
    BoardRevision,
    BoardScope,
    BoardStatus,
    BoardStudent,
)
from app.models.user import User, UserRole
from app.repositories.academic import AcademicRepository
from app.repositories.boards import BoardRepository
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
from app.services.audit import add_audit_log


class BoardService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.academic_repo = AcademicRepository(db)
        self.repo = BoardRepository(db)

    async def create(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        payload: BoardCreate,
        actor: User,
    ) -> BoardDetails:
        return await self.create_for_students(
            course_id,
            [student_id],
            payload,
            actor,
        )

    async def create_collection(
        self,
        payload: BoardCollectionCreate,
        actor: User,
    ) -> BoardDetails:
        return await self.create_for_students(
            payload.course_id,
            payload.student_ids,
            payload,
            actor,
        )

    async def create_personal(
        self,
        payload: BoardCreate,
        actor: User,
    ) -> BoardDetails:
        if actor.role is not UserRole.STUDENT:
            raise PermissionDeniedError("Only students can create personal boards")
        title = payload.title.strip()
        if not title:
            raise DomainValidationError("Board title cannot be empty")
        self._validate_state_size(payload.initial_state)
        board = Board(
            course_id=None,
            student_id=actor.id,
            created_by_id=actor.id,
            updated_by_id=actor.id,
            title=title,
            scope=BoardScope.PERSONAL,
            state=payload.initial_state,
            state_version=1,
        )
        self.db.add(board)
        await self.db.flush()
        self.db.add(BoardStudent(board_id=board.id, student_id=actor.id))
        self.db.add(
            BoardRevision(
                board_id=board.id,
                version=1,
                state=payload.initial_state,
                saved_by_id=actor.id,
            )
        )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.personal_created",
            target_type="board",
            target_id=str(board.id),
        )
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, [actor.id])

    async def create_for_students(
        self,
        course_id: uuid.UUID,
        student_ids: list[uuid.UUID],
        payload: BoardCreate,
        actor: User,
    ) -> BoardDetails:
        if not student_ids:
            raise DomainValidationError("At least one student is required")
        for student_id in student_ids:
            await self._require_access(
                course_id,
                student_id,
                actor,
                require_active_enrollment=True,
            )
        title = payload.title.strip()
        if not title:
            raise DomainValidationError("Board title cannot be empty")
        self._validate_state_size(payload.initial_state)
        board = Board(
            course_id=course_id,
            student_id=student_ids[0],
            created_by_id=actor.id,
            updated_by_id=actor.id,
            title=title,
            scope=BoardScope.SHARED,
            state=payload.initial_state,
            state_version=1,
        )
        self.db.add(board)
        await self.db.flush()
        self.db.add_all(
            BoardStudent(board_id=board.id, student_id=student_id)
            for student_id in student_ids
        )
        self.db.add(
            BoardRevision(
                board_id=board.id,
                version=1,
                state=payload.initial_state,
                saved_by_id=actor.id,
            )
        )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.created",
            target_type="board",
            target_id=str(board.id),
            details={
                "course_id": str(course_id),
                "student_ids": [str(student_id) for student_id in student_ids],
            },
        )
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, student_ids)

    async def list_for_student_course(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        actor: User,
        *,
        include_archived: bool,
    ) -> list[BoardRead]:
        await self._require_access(course_id, student_id, actor)
        boards = await self.repo.list_for_student_course(
            course_id,
            student_id,
            include_archived=include_archived,
        )
        return await self._reads(boards)

    async def list_accessible(
        self,
        actor: User,
        *,
        course_id: uuid.UUID | None,
        student_id: uuid.UUID | None,
        include_archived: bool,
    ) -> list[BoardRead]:
        boards = await self.repo.list_accessible(
            actor,
            course_id=course_id,
            student_id=student_id,
            include_archived=include_archived,
        )
        return await self._reads(boards)

    async def get_details(self, board_id: uuid.UUID, actor: User) -> BoardDetails:
        board = await self._get_board(board_id)
        await self._require_board_access(board, actor)
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def update(self, board_id: uuid.UUID, payload: BoardUpdate, actor: User) -> BoardDetails:
        board = await self._get_active_board(board_id, actor, for_update=True)
        await self._require_board_management(board, actor)
        title = payload.title.strip()
        if not title:
            raise DomainValidationError("Board title cannot be empty")
        board.title = title
        board.updated_by_id = actor.id
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def save_state(
        self, board_id: uuid.UUID, payload: BoardStateUpdate, actor: User
    ) -> BoardDetails:
        board = await self._get_active_board(board_id, actor, for_update=True)
        self._require_expected_version(board, payload.expected_version)
        self._validate_state_size(payload.state)
        if board.state == payload.state:
            await self.db.rollback()
            return self._details(board, await self.repo.list_student_ids(board.id))
        board.state = payload.state
        board.state_version += 1
        board.updated_by_id = actor.id
        self.db.add(
            BoardRevision(
                board_id=board.id,
                version=board.state_version,
                state=payload.state,
                saved_by_id=actor.id,
            )
        )
        await self.db.flush()
        await self.repo.prune_revisions(board.id, keep=settings.board_revision_limit)
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def save_realtime_state(
        self,
        board_id: uuid.UUID,
        state: dict[str, object],
        actor: User,
    ) -> BoardDetails:
        """Merge and persist an Excalidraw scene received over the live channel."""
        board = await self._get_active_board(board_id, actor, for_update=True)
        merged_state = self._merge_realtime_state(board.state, state)
        self._validate_state_size(merged_state)
        if board.state == merged_state:
            await self.db.rollback()
            return self._details(board, await self.repo.list_student_ids(board.id))
        board.state = merged_state
        board.state_version += 1
        board.updated_by_id = actor.id
        self.db.add(
            BoardRevision(
                board_id=board.id,
                version=board.state_version,
                state=merged_state,
                saved_by_id=actor.id,
            )
        )
        await self.db.flush()
        await self.repo.prune_revisions(board.id, keep=settings.board_revision_limit)
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def list_revisions(
        self, board_id: uuid.UUID, actor: User, *, limit: int
    ) -> list[BoardRevisionRead]:
        board = await self._get_board(board_id)
        await self._require_board_access(board, actor)
        revisions = await self.repo.list_revisions_with_authors(board.id, limit=limit)
        return [
            BoardRevisionRead(
                id=revision.id,
                board_id=revision.board_id,
                version=revision.version,
                saved_by_id=revision.saved_by_id,
                saved_by_name=saved_by_name,
                created_at=revision.created_at,
            )
            for revision, saved_by_name in revisions
        ]

    async def restore_revision(
        self,
        board_id: uuid.UUID,
        revision_id: uuid.UUID,
        payload: BoardRevisionRestore,
        actor: User,
    ) -> BoardDetails:
        board = await self._get_active_board(board_id, actor, for_update=True)
        self._require_expected_version(board, payload.expected_version)
        revision = await self.repo.get_revision(board.id, revision_id)
        if not revision:
            raise ResourceNotFoundError("Board revision not found")
        board.state = revision.state
        board.state_version += 1
        board.updated_by_id = actor.id
        self.db.add(
            BoardRevision(
                board_id=board.id,
                version=board.state_version,
                state=revision.state,
                saved_by_id=actor.id,
            )
        )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.revision_restored",
            target_type="board",
            target_id=str(board.id),
            details={"revision_id": str(revision.id), "version": revision.version},
        )
        await self.db.flush()
        await self.repo.prune_revisions(board.id, keep=settings.board_revision_limit)
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def archive(self, board_id: uuid.UUID, actor: User) -> None:
        board = await self._get_board(board_id, for_update=True)
        await self._require_board_access(board, actor)
        await self._require_board_management(board, actor)
        if board.status is BoardStatus.ARCHIVED:
            await self.db.rollback()
            return
        board.status = BoardStatus.ARCHIVED
        board.updated_by_id = actor.id
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.archived",
            target_type="board",
            target_id=str(board.id),
        )
        await self.db.commit()

    async def restore(self, board_id: uuid.UUID, actor: User) -> BoardDetails:
        board = await self._get_board(board_id, for_update=True)
        await self._require_board_access(board, actor)
        await self._require_board_management(board, actor)
        if board.status is BoardStatus.ACTIVE:
            await self.db.rollback()
            return self._details(board, await self.repo.list_student_ids(board.id))
        board.status = BoardStatus.ACTIVE
        board.updated_by_id = actor.id
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.restored",
            target_type="board",
            target_id=str(board.id),
        )
        await self.db.flush()
        await self.db.refresh(board)
        await self.db.commit()
        return self._details(board, await self.repo.list_student_ids(board.id))

    async def delete_permanently(self, board_id: uuid.UUID, actor: User) -> None:
        board = await self._get_board(board_id, for_update=True)
        await self._require_board_access(board, actor)
        await self._require_board_management(board, actor)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="board.deleted",
            target_type="board",
            target_id=str(board.id),
            details={
                "course_id": str(board.course_id) if board.course_id else None,
                "scope": board.scope.value,
                "title": board.title,
            },
        )
        await self.db.delete(board)
        await self.db.commit()

    async def _get_active_board(
        self, board_id: uuid.UUID, actor: User, *, for_update: bool
    ) -> Board:
        board = await self._get_board(board_id, for_update=for_update)
        await self._require_board_access(board, actor)
        if board.status is not BoardStatus.ACTIVE:
            raise ConflictError("An archived board cannot be changed")
        return board

    async def _require_board_access(self, board: Board, actor: User) -> None:
        if board.scope is BoardScope.PERSONAL:
            if actor.role is UserRole.ADMIN or (
                actor.role is UserRole.STUDENT and board.student_id == actor.id
            ):
                return
            raise PermissionDeniedError("You do not have access to this personal board")
        if board.course_id is None:
            raise ResourceNotFoundError("Course not found")
        course = await self.academic_repo.get_course(board.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is UserRole.ADMIN:
            return
        if actor.role is UserRole.TEACHER and course.teacher_id == actor.id:
            return
        if actor.role is UserRole.STUDENT and await self.repo.has_student_access(
            board.id, actor.id
        ):
            enrollment = await self.academic_repo.get_enrollment(board.course_id, actor.id)
            if enrollment and enrollment.status is not EnrollmentStatus.REMOVED:
                return
        raise PermissionDeniedError("You do not have access to this board")

    async def _require_board_management(self, board: Board, actor: User) -> None:
        if actor.role is UserRole.ADMIN:
            return
        if board.scope is BoardScope.PERSONAL:
            if actor.role is UserRole.STUDENT and board.student_id == actor.id:
                return
            raise PermissionDeniedError("Only the owner can manage this personal board")
        if board.course_id is None:
            raise ResourceNotFoundError("Course not found")
        course = await self.academic_repo.get_course(board.course_id)
        if course and actor.role is UserRole.TEACHER and course.teacher_id == actor.id:
            return
        raise PermissionDeniedError("Only the course teacher can manage this board")

    async def _reads(self, boards: list[Board]) -> list[BoardRead]:
        student_ids = await self.repo.list_student_ids_for_boards(
            [board.id for board in boards]
        )
        course_titles = await self.repo.course_titles(
            {board.course_id for board in boards if board.course_id is not None}
        )
        return [
            BoardRead.model_validate(board).model_copy(
                update={
                    "student_ids": student_ids.get(board.id, [board.student_id]),
                    "course_title": course_titles.get(board.course_id),
                }
            )
            for board in boards
        ]

    @staticmethod
    def _details(board: Board, student_ids: list[uuid.UUID]) -> BoardDetails:
        return BoardDetails.model_validate(board).model_copy(
            update={"student_ids": student_ids or [board.student_id]}
        )

    async def _get_board(self, board_id: uuid.UUID, *, for_update: bool = False) -> Board:
        board = await self.repo.get(board_id, for_update=for_update)
        if not board:
            raise ResourceNotFoundError("Board not found")
        return board

    async def _require_access(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        actor: User,
        *,
        require_active_enrollment: bool = False,
    ) -> None:
        course = await self.academic_repo.get_course(course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        enrollment = await self.academic_repo.get_enrollment(course_id, student_id)
        if not enrollment:
            raise ResourceNotFoundError("Course enrollment not found")
        if require_active_enrollment and enrollment.status is not EnrollmentStatus.ACTIVE:
            raise ConflictError("Boards can only be created for active enrollments")
        if actor.role is UserRole.ADMIN:
            return
        if actor.role is UserRole.TEACHER and course.teacher_id == actor.id:
            return
        if (
            actor.role is UserRole.STUDENT
            and actor.id == student_id
            and enrollment.status is not EnrollmentStatus.REMOVED
        ):
            return
        raise PermissionDeniedError("You do not have access to this board")

    @staticmethod
    def _require_expected_version(board: Board, expected_version: int) -> None:
        if board.state_version != expected_version:
            raise ConflictError(
                f"Board version conflict: expected {expected_version}, "
                f"current {board.state_version}"
            )

    @staticmethod
    def _validate_state_size(state: dict[str, object]) -> None:
        size = len(json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode())
        if size > settings.max_board_state_bytes:
            raise DomainValidationError(
                f"Board state exceeds the {settings.max_board_state_bytes}-byte limit"
            )

    @staticmethod
    def _merge_realtime_state(
        current: dict[str, object], incoming: dict[str, object]
    ) -> dict[str, object]:
        if incoming.get("type") != "excalidraw":
            raise DomainValidationError("Realtime board state must be an Excalidraw scene")
        incoming_elements = incoming.get("elements")
        if not isinstance(incoming_elements, list):
            raise DomainValidationError("Excalidraw scene elements must be a list")

        current_elements = current.get("elements")
        existing_by_id = (
            {
                item["id"]: item
                for item in current_elements
                if (
                    isinstance(item, dict)
                    and isinstance(item.get("id"), str)
                    and isinstance(item.get("version"), int)
                )
            }
            if isinstance(current_elements, list)
            else {}
        )

        merged_by_id = dict(existing_by_id)
        incoming_order: list[str] = []
        for item in incoming_elements:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise DomainValidationError("Every Excalidraw element must have an id")
            element_id = item["id"]
            incoming_order.append(element_id)
            existing = merged_by_id.get(element_id)
            existing_version = existing.get("version", 0) if existing else -1
            incoming_version = item.get("version", 0)
            if not isinstance(existing_version, int) or not isinstance(incoming_version, int):
                raise DomainValidationError("Excalidraw element version must be an integer")
            if existing is None or incoming_version >= existing_version:
                merged_by_id[element_id] = item

        ordered_ids = incoming_order + [
            element_id for element_id in existing_by_id if element_id not in incoming_order
        ]
        current_files = current.get("files") if isinstance(current.get("files"), dict) else {}
        incoming_files = incoming.get("files") if isinstance(incoming.get("files"), dict) else {}
        return {
            "type": "excalidraw",
            "version": 2,
            "source": "edulens-realtime",
            "elements": [merged_by_id[element_id] for element_id in ordered_ids],
            "appState": (
                incoming.get("appState") if isinstance(incoming.get("appState"), dict) else {}
            ),
            "files": {**current_files, **incoming_files},
        }
