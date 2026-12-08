import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, TeacherOrAdminUser
from app.schemas.academic import (
    SubjectCreate,
    SubjectRead,
    SubjectUpdate,
    TopicCreate,
    TopicRead,
    TopicUpdate,
)
from app.services.catalog import CatalogService

router = APIRouter()


@router.post("", response_model=SubjectRead, status_code=status.HTTP_201_CREATED)
async def create_subject(
    payload: SubjectCreate, actor: TeacherOrAdminUser, db: DbSession
) -> SubjectRead:
    return await CatalogService(db).create_subject(payload, actor)


@router.get("", response_model=list[SubjectRead])
async def list_subjects(
    user: CurrentUser,
    db: DbSession,
    include_archived: Annotated[bool, Query()] = False,
) -> list[SubjectRead]:
    del user
    return await CatalogService(db).list_subjects(include_archived=include_archived)


@router.get("/{subject_id}", response_model=SubjectRead)
async def get_subject(subject_id: uuid.UUID, user: CurrentUser, db: DbSession) -> SubjectRead:
    del user
    return await CatalogService(db).get_subject(subject_id)


@router.patch("/{subject_id}", response_model=SubjectRead)
async def update_subject(
    subject_id: uuid.UUID,
    payload: SubjectUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> SubjectRead:
    return await CatalogService(db).update_subject(subject_id, payload, actor)


@router.post(
    "/{subject_id}/topics",
    response_model=TopicRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_topic(
    subject_id: uuid.UUID,
    payload: TopicCreate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> TopicRead:
    return await CatalogService(db).create_topic(subject_id, payload, actor)


@router.get("/{subject_id}/topics", response_model=list[TopicRead])
async def list_topics(
    subject_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    include_archived: Annotated[bool, Query()] = False,
) -> list[TopicRead]:
    del user
    return await CatalogService(db).list_topics(subject_id, include_archived=include_archived)


@router.patch("/topics/{topic_id}", response_model=TopicRead)
async def update_topic(
    topic_id: uuid.UUID,
    payload: TopicUpdate,
    actor: TeacherOrAdminUser,
    db: DbSession,
) -> TopicRead:
    return await CatalogService(db).update_topic(topic_id, payload, actor)
