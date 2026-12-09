import uuid
from datetime import UTC, datetime
from typing import Any, BinaryIO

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
    SubmissionAnswerRead,
    SubmissionFullDetails,
    SubmissionRead,
)
from app.services.assignment_access import AssignmentAccess
from app.services.audit import add_audit_log
from app.services.uploads import prepare_upload
from app.storage.base import ObjectStorage


class SubmissionService:
    def __init__(self, db: AsyncSession, storage: ObjectStorage | None = None) -> None:
        self.db = db
        self.repo = AssignmentRepository(db)
        self.access = AssignmentAccess(db)
        self.storage = storage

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

    async def upload_attachment(
        self,
        submission_id: uuid.UUID,
        *,
        answer_id: uuid.UUID | None,
        original_filename: str,
        content_type: str,
        file: BinaryIO,
        actor: User,
    ) -> SubmissionAttachment:
        if self.storage is None:
            raise RuntimeError("Object storage is required for attachment uploads")
        submission, assignment = await self.access.require_view_submission(submission_id, actor)
        self._require_owned_draft(submission, actor)
        if answer_id:
            answer = await self.repo.get_answer_by_id(answer_id)
            if not answer or answer.submission_id != submission.id:
                raise DomainValidationError("Attachment answer must belong to this submission")
        upload = await prepare_upload(
            file,
            original_filename=original_filename,
            content_type=content_type,
        )
        object_key = (
            f"assignments/{assignment.id}/submissions/{submission.id}/"
            f"{uuid.uuid4()}-{upload.safe_filename}"
        )
        await self.storage.put_file(
            object_key,
            file,
            content_type=upload.content_type,
            checksum_sha256=upload.checksum_sha256,
        )
        attachment = SubmissionAttachment(
            submission_id=submission.id,
            answer_id=answer_id,
            object_key=object_key,
            original_filename=upload.original_filename,
            content_type=upload.content_type,
            size_bytes=upload.size_bytes,
            checksum_sha256=upload.checksum_sha256,
        )
        try:
            self.db.add(attachment)
            await self.db.flush()
            add_audit_log(
                self.db,
                actor_user_id=actor.id,
                action="submission.attachment_uploaded",
                target_type="submission_attachment",
                target_id=str(attachment.id),
                details={
                    "submission_id": str(submission.id),
                    "size_bytes": upload.size_bytes,
                },
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            await self.storage.delete_object(object_key)
            raise
        return attachment

    async def get_attachment(
        self, submission_id: uuid.UUID, attachment_id: uuid.UUID, actor: User
    ) -> SubmissionAttachment:
        await self.access.require_view_submission(submission_id, actor)
        attachment = await self.repo.get_attachment(attachment_id)
        if not attachment or attachment.submission_id != submission_id:
            raise ResourceNotFoundError("Attachment not found")
        return attachment

    async def delete_attachment(
        self, submission_id: uuid.UUID, attachment_id: uuid.UUID, actor: User
    ) -> None:
        if self.storage is None:
            raise RuntimeError("Object storage is required for attachment deletion")
        submission, _ = await self.access.require_view_submission(submission_id, actor)
        self._require_owned_draft(submission, actor)
        attachment = await self.repo.get_attachment(attachment_id)
        if not attachment or attachment.submission_id != submission.id:
            raise ResourceNotFoundError("Attachment not found")
        await self.storage.delete_object(attachment.object_key)
        await self.db.delete(attachment)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="submission.attachment_deleted",
            target_type="submission_attachment",
            target_id=str(attachment.id),
            details={"submission_id": str(submission.id)},
        )
        await self.db.commit()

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
