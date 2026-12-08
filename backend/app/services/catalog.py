import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import Subject, Topic
from app.models.user import User, UserRole
from app.repositories.academic import AcademicRepository
from app.repositories.identity import IdentityRepository
from app.schemas.academic import SubjectCreate, SubjectUpdate, TopicCreate, TopicUpdate
from app.services.audit import add_audit_log


class CatalogService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AcademicRepository(db)
        self.identity_repo = IdentityRepository(db)

    async def get_subject(self, subject_id: uuid.UUID) -> Subject:
        subject = await self.repo.get_subject(subject_id)
        if not subject:
            raise ResourceNotFoundError("Subject not found")
        return subject

    async def list_subjects(self, *, include_archived: bool) -> list[Subject]:
        return await self.repo.list_subjects(include_archived=include_archived)

    async def create_subject(self, payload: SubjectCreate, actor: User) -> Subject:
        owner_id = payload.owner_id or actor.id
        if actor.role is not UserRole.ADMIN and owner_id != actor.id:
            raise PermissionDeniedError("A teacher can create only their own subjects")
        owner = await self.identity_repo.get_user_by_id(owner_id)
        if (
            not owner
            or not owner.is_active
            or owner.role
            not in {
                UserRole.TEACHER,
                UserRole.ADMIN,
            }
        ):
            raise DomainValidationError("Subject owner must be an active teacher or administrator")

        subject = Subject(
            owner_id=owner_id,
            name=payload.name.strip(),
            description=payload.description,
            color=payload.color,
        )
        self.db.add(subject)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="subject.created",
            target_type="subject",
            target_id=str(subject.id),
        )
        try:
            await self.db.flush()
            await self.db.refresh(subject)
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ConflictError("This owner already has a subject with the same name") from exc
        return subject

    async def update_subject(
        self, subject_id: uuid.UUID, payload: SubjectUpdate, actor: User
    ) -> Subject:
        subject = await self.get_subject(subject_id)
        self._require_catalog_owner(subject, actor)
        updates = payload.model_dump(exclude_unset=True)
        if "name" in updates:
            updates["name"] = updates["name"].strip()
        for field, value in updates.items():
            setattr(subject, field, value)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="subject.updated",
            target_type="subject",
            target_id=str(subject.id),
            details={"fields": sorted(updates)},
        )
        try:
            await self.db.flush()
            await self.db.refresh(subject)
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ConflictError("This owner already has a subject with the same name") from exc
        return subject

    async def list_topics(self, subject_id: uuid.UUID, *, include_archived: bool) -> list[Topic]:
        await self.get_subject(subject_id)
        return await self.repo.list_topics(subject_id, include_archived=include_archived)

    async def create_topic(self, subject_id: uuid.UUID, payload: TopicCreate, actor: User) -> Topic:
        subject = await self.get_subject(subject_id)
        self._require_catalog_owner(subject, actor)
        if payload.parent_id:
            parent = await self.repo.get_topic(payload.parent_id)
            if not parent or parent.subject_id != subject.id:
                raise DomainValidationError("Parent topic must belong to the same subject")
        topic = Topic(
            subject_id=subject.id,
            parent_id=payload.parent_id,
            title=payload.title.strip(),
            description=payload.description,
            position=payload.position,
        )
        self.db.add(topic)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="topic.created",
            target_type="topic",
            target_id=str(topic.id),
            details={"subject_id": str(subject.id)},
        )
        await self.db.flush()
        await self.db.refresh(topic)
        await self.db.commit()
        return topic

    async def update_topic(self, topic_id: uuid.UUID, payload: TopicUpdate, actor: User) -> Topic:
        topic = await self.repo.get_topic(topic_id)
        if not topic:
            raise ResourceNotFoundError("Topic not found")
        subject = await self.get_subject(topic.subject_id)
        self._require_catalog_owner(subject, actor)
        updates = payload.model_dump(exclude_unset=True)
        if "parent_id" in updates and updates["parent_id"]:
            await self._validate_parent(topic, updates["parent_id"])
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        for field, value in updates.items():
            setattr(topic, field, value)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="topic.updated",
            target_type="topic",
            target_id=str(topic.id),
            details={"fields": sorted(updates)},
        )
        await self.db.flush()
        await self.db.refresh(topic)
        await self.db.commit()
        return topic

    async def _validate_parent(self, topic: Topic, parent_id: uuid.UUID) -> None:
        if parent_id == topic.id:
            raise DomainValidationError("A topic cannot be its own parent")
        cursor = await self.repo.get_topic(parent_id)
        if not cursor or cursor.subject_id != topic.subject_id:
            raise DomainValidationError("Parent topic must belong to the same subject")
        visited: set[uuid.UUID] = set()
        while cursor:
            if cursor.id == topic.id:
                raise DomainValidationError("Topic hierarchy cannot contain a cycle")
            if cursor.id in visited or cursor.parent_id is None:
                break
            visited.add(cursor.id)
            cursor = await self.repo.get_topic(cursor.parent_id)

    @staticmethod
    def _require_catalog_owner(subject: Subject, actor: User) -> None:
        if actor.role is not UserRole.ADMIN and subject.owner_id != actor.id:
            raise PermissionDeniedError("Only the subject owner can change its catalog")
