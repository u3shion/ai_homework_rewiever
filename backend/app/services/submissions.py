import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.assignments import (
    AssignmentItem,
    AssignmentItemType,
    AssignmentStatus,
    RecipientStatus,
    Submission,
    SubmissionAnswer,
    SubmissionAttachment,
    SubmissionStatus,
)
from app.models.user import User, UserRole
from app.repositories.assignments import AssignmentRepository
from app.schemas.assignments import (
    AnswerUpsert,
    AttachmentMetadataCreate,
    SubmissionAnswerRead,
    SubmissionFullDetails,
    SubmissionRead,
)
from app.services.assignment_access import AssignmentAccess
from app.services.audit import add_audit_log


class SubmissionService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AssignmentRepository(db)
        self.access = AssignmentAccess(db)

    async def create_draft(self, assignment_id: uuid.UUID, actor: User) -> Submission:
        if actor.role is not UserRole.STUDENT:
            raise PermissionDeniedError("Only a student can create a submission")
        assignment = await self.access.require_view_assignment(assignment_id, actor)
        if assignment.status is not AssignmentStatus.PUBLISHED:
            raise ConflictError("This assignment is not accepting submissions")
        recipient = await self.repo.get_recipient(assignment.id, actor.id)
        if not recipient:
            raise PermissionDeniedError("This assignment is not assigned to you")
        if recipient.status in {RecipientStatus.SUBMITTED, RecipientStatus.IN_REVIEW}:
            raise ConflictError("The current attempt is already awaiting review")
        if recipient.status is RecipientStatus.GRADED:
            raise ConflictError("This assignment has already been graded")
        if await self.repo.get_draft_submission(assignment.id, actor.id):
            raise ConflictError("A draft submission already exists")
        attempts = await self.repo.count_attempts(assignment.id, actor.id)
        if attempts >= assignment.max_attempts:
            raise ConflictError("Maximum number of attempts reached")
        previous = await self.repo.list_student_submissions(assignment.id, actor.id)
        for item in previous:
            if item.status is SubmissionStatus.SUBMITTED:
                item.status = SubmissionStatus.SUPERSEDED
        submission = Submission(
            assignment_id=assignment.id,
            student_id=actor.id,
            attempt_number=attempts + 1,
            status=SubmissionStatus.DRAFT,
        )
        self.db.add(submission)
        recipient.status = RecipientStatus.IN_PROGRESS
        recipient.last_activity_at = datetime.now(UTC)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="submission.created",
            target_type="submission",
            target_id=str(submission.id),
            details={"assignment_id": str(assignment.id), "attempt": submission.attempt_number},
        )
        await self.db.commit()
        return submission

    async def list_my(self, assignment_id: uuid.UUID, actor: User) -> list[Submission]:
        if actor.role is not UserRole.STUDENT:
            raise PermissionDeniedError("Only a student can use this endpoint")
        await self.access.require_view_assignment(assignment_id, actor)
        return await self.repo.list_student_submissions(assignment_id, actor.id)

    async def list_for_assignment(self, assignment_id: uuid.UUID, actor: User) -> list[Submission]:
        await self.access.require_manage_assignment(assignment_id, actor)
        return await self.repo.list_assignment_submissions(assignment_id)

    async def get_details(self, submission_id: uuid.UUID, actor: User) -> SubmissionFullDetails:
        submission, _ = await self.access.require_view_submission(submission_id, actor)
        answers = await self.repo.list_answers(submission.id)
        attachments = await self.repo.list_attachments(submission.id)
        return SubmissionFullDetails(
            **SubmissionRead.model_validate(submission).model_dump(),
            answers=[SubmissionAnswerRead.model_validate(answer) for answer in answers],
            attachments=attachments,
        )

    async def upsert_answer(
        self,
        submission_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: AnswerUpsert,
        actor: User,
    ) -> SubmissionAnswer:
        submission, assignment = await self.access.require_view_submission(submission_id, actor)
        self._require_owned_draft(submission, actor)
        item = await self.repo.get_item(item_id)
        if not item or item.assignment_id != assignment.id:
            raise ResourceNotFoundError("Assignment item not found")
        self._validate_answer(item, payload.content)
        answer = await self.repo.get_answer(submission.id, item.id)
        if answer:
            answer.content = payload.content
        else:
            answer = SubmissionAnswer(
                submission_id=submission.id,
                item_id=item.id,
                content=payload.content,
            )
            self.db.add(answer)
        recipient = await self.repo.get_recipient(assignment.id, actor.id)
        if recipient:
            recipient.last_activity_at = datetime.now(UTC)
        await self.db.flush()
        await self.db.refresh(answer)
        await self.db.commit()
        return answer

    async def register_attachment(
        self,
        submission_id: uuid.UUID,
        payload: AttachmentMetadataCreate,
        actor: User,
    ) -> SubmissionAttachment:
        submission, assignment = await self.access.require_view_submission(submission_id, actor)
        self._require_owned_draft(submission, actor)
        if payload.answer_id:
            answer = await self.repo.get_answer_by_id(payload.answer_id)
            if not answer or answer.submission_id != submission.id:
                raise DomainValidationError("Attachment answer must belong to this submission")
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", payload.original_filename).strip("._")
        safe_name = safe_name[:120] or "file"
        attachment = SubmissionAttachment(
            submission_id=submission.id,
            answer_id=payload.answer_id,
            object_key=(
                f"assignments/{assignment.id}/submissions/{submission.id}/"
                f"{uuid.uuid4()}-{safe_name}"
            ),
            original_filename=payload.original_filename,
            content_type=payload.content_type,
            size_bytes=payload.size_bytes,
            checksum_sha256=payload.checksum_sha256.lower(),
        )
        self.db.add(attachment)
        await self.db.flush()
        await self.db.commit()
        return attachment

    async def submit(self, submission_id: uuid.UUID, actor: User) -> Submission:
        submission, assignment = await self.access.require_view_submission(submission_id, actor)
        self._require_owned_draft(submission, actor)
        if assignment.status is not AssignmentStatus.PUBLISHED:
            raise ConflictError("This assignment is not accepting submissions")
        items = await self.repo.list_items(assignment.id)
        answers = await self.repo.list_answers(submission.id)
        answers_by_item = {answer.item_id: answer for answer in answers}
        missing = [item.id for item in items if item.id not in answers_by_item]
        if missing:
            raise ConflictError("Every assignment item must have an answer")
        attachments = await self.repo.list_attachments(submission.id)
        attachment_answer_ids = {item.answer_id for item in attachments if item.answer_id}
        for item in items:
            if (
                item.item_type is AssignmentItemType.FILE
                and answers_by_item[item.id].id not in attachment_answer_ids
            ):
                raise ConflictError("Every file item must have an attachment")
        now = datetime.now(UTC)
        submission.status = SubmissionStatus.SUBMITTED
        submission.submitted_at = now
        recipient = await self.repo.get_recipient(assignment.id, actor.id)
        if not recipient:
            raise ResourceNotFoundError("Assignment recipient not found")
        recipient.status = RecipientStatus.SUBMITTED
        recipient.last_activity_at = now
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="submission.submitted",
            target_type="submission",
            target_id=str(submission.id),
        )
        await self.db.flush()
        await self.db.refresh(submission)
        await self.db.commit()
        return submission

    @staticmethod
    def _require_owned_draft(submission: Submission, actor: User) -> None:
        if actor.role is not UserRole.STUDENT or submission.student_id != actor.id:
            raise PermissionDeniedError("Only the submission owner can change it")
        if submission.status is not SubmissionStatus.DRAFT:
            raise ConflictError("A submitted attempt is immutable")

    @staticmethod
    def _validate_answer(item: AssignmentItem, content: dict[str, Any]) -> None:
        if item.item_type is AssignmentItemType.TEXT:
            if not isinstance(content.get("text"), str):
                raise DomainValidationError("A text answer requires a text field")
        elif item.item_type is AssignmentItemType.TEST:
            selected = content.get("selected")
            if not isinstance(selected, list):
                raise DomainValidationError("A test answer requires a selected list")
        elif item.item_type is AssignmentItemType.CODE:
            if not isinstance(content.get("language"), str) or not isinstance(
                content.get("source"), str
            ):
                raise DomainValidationError("A code answer requires language and source")
            allowed = item.config.get("allowed_languages", [])
            if content["language"] not in allowed:
                raise DomainValidationError("This programming language is not allowed")
        elif item.item_type is AssignmentItemType.FILE and content:
            raise DomainValidationError("File answers store content in attachments")
