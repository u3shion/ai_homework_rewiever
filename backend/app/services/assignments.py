import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.assignments import (
    Assignment,
    AssignmentItem,
    AssignmentRecipient,
    AssignmentStatus,
    AssignmentTopic,
    CourseCriterion,
    RecipientStatus,
    RubricCriterion,
)
from app.models.user import User, UserRole
from app.repositories.academic import AcademicRepository
from app.repositories.assignments import AssignmentRepository
from app.schemas.assignments import (
    AssignmentAuthoringDetails,
    AssignmentCreate,
    AssignmentDetails,
    AssignmentItemAuthorRead,
    AssignmentItemCreate,
    AssignmentItemRead,
    AssignmentItemUpdate,
    AssignmentListItem,
    AssignmentPublishRequest,
    AssignmentRead,
    AssignmentRecipientRead,
    AssignmentUpdate,
    CourseCriterionCreate,
    CriterionAuthorRead,
    CriterionCreate,
    CriterionRead,
    CriterionUpdate,
)
from app.services.assignment_access import AssignmentAccess
from app.services.audit import add_audit_log


class AssignmentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AssignmentRepository(db)
        self.academic_repo = AcademicRepository(db)
        self.access = AssignmentAccess(db)

    async def create(self, payload: AssignmentCreate, actor: User) -> Assignment:
        course = await self.academic_repo.get_course(payload.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can create assignments")
        topics = []
        for topic_id in payload.topic_ids:
            topic = await self.academic_repo.get_topic(topic_id)
            if not topic or topic.subject_id != course.subject_id or topic.is_archived:
                raise DomainValidationError(
                    "Every assignment topic must be active and belong to the course subject"
                )
            topics.append(topic)
        assignment = Assignment(
            course_id=course.id,
            created_by_id=actor.id,
            title=payload.title.strip(),
            description=payload.description,
            instructions=payload.instructions,
            due_at=payload.due_at,
            max_score=payload.max_score,
            max_attempts=payload.max_attempts,
        )
        self.db.add(assignment)
        await self.db.flush()
        for topic in topics:
            self.db.add(AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id))
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="assignment.created",
            target_type="assignment",
            target_id=str(assignment.id),
            details={"course_id": str(course.id)},
        )
        await self.db.commit()
        return assignment

    async def list_for_user(self, actor: User) -> list[AssignmentListItem]:
        assignments = await self.repo.list_assignments_for_user(actor)
        return [
            AssignmentListItem(
                **AssignmentRead.model_validate(assignment).model_dump(),
                course_title=course_title,
            )
            for assignment, course_title in assignments
        ]

    async def get_details(self, assignment_id: uuid.UUID, actor: User) -> AssignmentDetails:
        assignment = await self.access.require_view_assignment(assignment_id, actor)
        items = await self.repo.list_items(assignment.id)
        criteria = await self.repo.list_criteria(assignment.id)
        topics = await self.repo.list_topics(assignment.id)
        recipient = (
            await self.repo.get_recipient(assignment.id, actor.id)
            if actor.role is UserRole.STUDENT
            else None
        )
        is_overdue = bool(
            recipient
            and self._is_overdue(assignment.due_at, recipient.status)
        )
        return AssignmentDetails(
            **AssignmentRead.model_validate(assignment).model_dump(),
            items=[AssignmentItemRead.model_validate(item) for item in items],
            criteria=[CriterionRead.model_validate(item) for item in criteria],
            topics=topics,
            recipient_status=recipient.status if recipient else None,
            is_overdue=is_overdue,
        )

    async def get_authoring_details(
        self, assignment_id: uuid.UUID, actor: User
    ) -> AssignmentAuthoringDetails:
        assignment = await self.access.require_manage_assignment(assignment_id, actor)
        items = await self.repo.list_items(assignment.id)
        criteria = await self.repo.list_criteria(assignment.id)
        topics = await self.repo.list_topics(assignment.id)
        recipients = await self.repo.list_recipients(assignment.id)
        return AssignmentAuthoringDetails(
            **AssignmentRead.model_validate(assignment).model_dump(),
            items=[AssignmentItemAuthorRead.model_validate(item) for item in items],
            criteria=[CriterionAuthorRead.model_validate(item) for item in criteria],
            topics=topics,
            recipients=[
                AssignmentRecipientRead(
                    student=student,
                    status=recipient.status,
                    assigned_at=recipient.assigned_at,
                    last_activity_at=recipient.last_activity_at,
                    completed_at=recipient.completed_at,
                    is_overdue=self._is_overdue(
                        assignment.due_at, recipient.status
                    ),
                )
                for recipient, student in recipients
            ],
        )

    async def update(
        self, assignment_id: uuid.UUID, payload: AssignmentUpdate, actor: User
    ) -> Assignment:
        assignment = await self._require_draft(assignment_id, actor)
        updates = payload.model_dump(exclude_unset=True)
        if "due_at" in updates and updates["due_at"] is not None:
            if updates["due_at"].tzinfo is None:
                raise DomainValidationError("due_at must include a timezone")
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        for field, value in updates.items():
            setattr(assignment, field, value)
        await self.db.flush()
        await self.db.refresh(assignment)
        await self.db.commit()
        return assignment

    async def add_item(
        self, assignment_id: uuid.UUID, payload: AssignmentItemCreate, actor: User
    ) -> AssignmentItem:
        assignment = await self._require_draft(assignment_id, actor)
        self._validate_item_configuration(payload.item_type.value, payload.config)
        item = AssignmentItem(
            assignment_id=assignment.id,
            item_type=payload.item_type,
            title=payload.title.strip(),
            prompt=payload.prompt.strip(),
            position=payload.position,
            max_score=payload.max_score,
            config=payload.config,
            reference_answer=payload.reference_answer,
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.commit()
        return item

    async def update_item(
        self,
        assignment_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: AssignmentItemUpdate,
        actor: User,
    ) -> AssignmentItem:
        await self._require_draft(assignment_id, actor)
        item = await self.repo.get_item(item_id)
        if not item or item.assignment_id != assignment_id:
            raise ResourceNotFoundError("Assignment item not found")
        updates = payload.model_dump(exclude_unset=True)
        next_config = updates.get("config", item.config)
        self._validate_item_configuration(item.item_type.value, next_config)
        for field in {"title", "prompt"} & updates.keys():
            updates[field] = updates[field].strip()
        for field, value in updates.items():
            setattr(item, field, value)
        await self.db.flush()
        await self.db.refresh(item)
        await self.db.commit()
        return item

    async def add_criterion(
        self, assignment_id: uuid.UUID, payload: CriterionCreate, actor: User
    ) -> RubricCriterion:
        assignment = await self._require_draft(assignment_id, actor)
        if payload.item_id:
            item = await self.repo.get_item(payload.item_id)
            if not item or item.assignment_id != assignment.id:
                raise DomainValidationError("Criterion item must belong to this assignment")
        library_criterion = None
        if payload.library_criterion_id:
            library_criterion = await self.repo.get_course_criterion(
                payload.library_criterion_id
            )
            if not library_criterion or library_criterion.course_id != assignment.course_id:
                raise DomainValidationError(
                    "Library criterion must belong to the assignment course"
                )
        criterion = RubricCriterion(
            assignment_id=assignment.id,
            item_id=payload.item_id,
            library_criterion_id=library_criterion.id if library_criterion else None,
            title=(library_criterion.title if library_criterion else payload.title.strip()),
            description=(
                library_criterion.description if library_criterion else payload.description
            ),
            guidance=(library_criterion.guidance if library_criterion else payload.guidance),
            position=payload.position,
            max_score=(library_criterion.max_score if library_criterion else payload.max_score),
        )
        self.db.add(criterion)
        if library_criterion:
            library_criterion.usage_count += 1
        await self.db.flush()
        await self.db.commit()
        return criterion

    async def list_course_criteria(
        self,
        course_id: uuid.UUID,
        actor: User,
        *,
        query: str | None,
        limit: int,
    ) -> list[CourseCriterion]:
        await self._require_managed_course(course_id, actor)
        normalized_query = query.strip() if query else None
        return await self.repo.list_course_criteria(
            course_id,
            query=normalized_query,
            limit=limit,
        )

    async def create_course_criterion(
        self,
        course_id: uuid.UUID,
        payload: CourseCriterionCreate,
        actor: User,
    ) -> CourseCriterion:
        course = await self._require_managed_course(course_id, actor)
        criterion = CourseCriterion(
            course_id=course.id,
            created_by_id=actor.id,
            title=payload.title.strip(),
            description=payload.description,
            guidance=payload.guidance,
            max_score=payload.max_score,
        )
        self.db.add(criterion)
        await self.db.flush()
        await self.db.refresh(criterion)
        await self.db.commit()
        return criterion

    async def update_criterion(
        self,
        assignment_id: uuid.UUID,
        criterion_id: uuid.UUID,
        payload: CriterionUpdate,
        actor: User,
    ) -> RubricCriterion:
        await self._require_draft(assignment_id, actor)
        criterion = await self.repo.get_criterion(criterion_id)
        if not criterion or criterion.assignment_id != assignment_id:
            raise ResourceNotFoundError("Rubric criterion not found")
        updates = payload.model_dump(exclude_unset=True)
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        for field, value in updates.items():
            setattr(criterion, field, value)
        await self.db.flush()
        await self.db.refresh(criterion)
        await self.db.commit()
        return criterion

    async def link_topic(self, assignment_id: uuid.UUID, topic_id: uuid.UUID, actor: User) -> None:
        assignment = await self._require_draft(assignment_id, actor)
        course = await self.academic_repo.get_course(assignment.course_id)
        topic = await self.academic_repo.get_topic(topic_id)
        if not course or not topic or topic.subject_id != course.subject_id or topic.is_archived:
            raise DomainValidationError("Topic must be active and belong to the course subject")
        if not await self.db.get(AssignmentTopic, (assignment.id, topic.id)):
            self.db.add(AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id))
            await self.db.commit()

    async def unlink_topic(
        self, assignment_id: uuid.UUID, topic_id: uuid.UUID, actor: User
    ) -> None:
        assignment = await self._require_draft(assignment_id, actor)
        link = await self.db.get(AssignmentTopic, (assignment.id, topic_id))
        if not link:
            raise ResourceNotFoundError("Assignment topic link not found")
        await self.db.delete(link)
        await self.db.commit()

    async def publish(
        self, assignment_id: uuid.UUID, payload: AssignmentPublishRequest, actor: User
    ) -> Assignment:
        assignment = await self._require_draft(assignment_id, actor)
        items = await self.repo.list_items(assignment.id)
        if not items:
            raise ConflictError("Assignment must contain at least one item")
        criteria = await self.repo.list_criteria(assignment.id)
        criteria_total = sum((item.max_score for item in criteria), Decimal("0"))
        items_total = sum((item.max_score for item in items), Decimal("0"))
        calculated_total = criteria_total or items_total
        if assignment.max_score == 0:
            assignment.max_score = calculated_total
        elif criteria_total > assignment.max_score:
            raise ConflictError("Rubric total cannot exceed assignment max_score")

        active_student_ids = set(
            await self.academic_repo.list_active_student_ids(assignment.course_id)
        )
        if assignment.target_student_id is not None:
            selected_ids = (
                set(payload.student_ids)
                if payload.student_ids is not None
                else {assignment.target_student_id}
            )
            if selected_ids != {assignment.target_student_id}:
                raise DomainValidationError(
                    "A personal assignment can only be published to its target student"
                )
        else:
            selected_ids = (
                set(payload.student_ids)
                if payload.student_ids is not None
                else active_student_ids
            )
        if not selected_ids:
            raise ConflictError("Assignment must have at least one recipient")
        if not selected_ids.issubset(active_student_ids):
            raise DomainValidationError("Every recipient must be actively enrolled in the course")
        for student_id in selected_ids:
            self.db.add(
                AssignmentRecipient(
                    assignment_id=assignment.id,
                    student_id=student_id,
                    status=RecipientStatus.ASSIGNED,
                )
            )
        assignment.status = AssignmentStatus.PUBLISHED
        assignment.published_at = datetime.now(UTC)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="assignment.published",
            target_type="assignment",
            target_id=str(assignment.id),
            details={"recipient_count": len(selected_ids)},
        )
        await self.db.flush()
        await self.db.refresh(assignment)
        await self.db.commit()
        return assignment

    async def close(self, assignment_id: uuid.UUID, actor: User) -> Assignment:
        assignment = await self.access.require_manage_assignment(assignment_id, actor)
        if assignment.status is not AssignmentStatus.PUBLISHED:
            raise ConflictError("Only a published assignment can be closed")
        assignment.status = AssignmentStatus.CLOSED
        assignment.closed_at = datetime.now(UTC)
        await self.db.flush()
        await self.db.refresh(assignment)
        await self.db.commit()
        return assignment

    async def archive(self, assignment_id: uuid.UUID, actor: User) -> Assignment:
        assignment = await self.access.require_manage_assignment(assignment_id, actor)
        if assignment.status is AssignmentStatus.ARCHIVED:
            return assignment
        now = datetime.now(UTC)
        assignment.status = AssignmentStatus.ARCHIVED
        assignment.closed_at = assignment.closed_at or now
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="assignment.archived",
            target_type="assignment",
            target_id=str(assignment.id),
            details={"reason": "manual"},
        )
        await self.db.flush()
        await self.db.refresh(assignment)
        await self.db.commit()
        return assignment

    async def _require_draft(self, assignment_id: uuid.UUID, actor: User) -> Assignment:
        assignment = await self.access.require_manage_assignment(assignment_id, actor)
        if assignment.status is not AssignmentStatus.DRAFT:
            raise ConflictError("Only a draft assignment can be changed")
        return assignment

    async def _require_managed_course(self, course_id: uuid.UUID, actor: User):
        course = await self.academic_repo.get_course(course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can manage criteria")
        return course

    @staticmethod
    def _validate_item_configuration(item_type: str, config: dict[str, object]) -> None:
        if item_type == "test":
            options = config.get("options")
            if not isinstance(options, list) or len(options) < 2:
                raise DomainValidationError("A test item requires at least two options")
        if item_type == "code":
            languages = config.get("allowed_languages")
            if not isinstance(languages, list) or not languages:
                raise DomainValidationError("A code item requires allowed_languages")

    @staticmethod
    def _is_overdue(
        due_at: datetime | None, recipient_status: RecipientStatus
    ) -> bool:
        if due_at is None or recipient_status in {
            RecipientStatus.SUBMITTED,
            RecipientStatus.IN_REVIEW,
            RecipientStatus.GRADED,
        }:
            return False
        normalized_due_at = due_at if due_at.tzinfo else due_at.replace(tzinfo=UTC)
        return normalized_due_at < datetime.now(UTC)
