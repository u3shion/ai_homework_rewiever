import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.boards import BoardScope, BoardStatus


class BoardCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    initial_state: dict[str, Any] = Field(default_factory=dict)


class BoardCollectionCreate(BoardCreate):
    course_id: uuid.UUID
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_student_ids(self) -> "BoardCollectionCreate":
        if len(set(self.student_ids)) != len(self.student_ids):
            raise ValueError("student_ids must be unique")
        return self


class BoardUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class BoardStateUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    state: dict[str, Any]


class BoardRevisionRestore(BaseModel):
    expected_version: int = Field(ge=1)


class BoardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID | None
    course_title: str | None = None
    student_id: uuid.UUID
    student_ids: list[uuid.UUID] = Field(default_factory=list)
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID
    title: str
    scope: BoardScope
    status: BoardStatus
    state_version: int
    created_at: datetime
    updated_at: datetime


class BoardDetails(BoardRead):
    state: dict[str, Any]


class BoardRevisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    board_id: uuid.UUID
    version: int
    saved_by_id: uuid.UUID
    saved_by_name: str
    created_at: datetime
