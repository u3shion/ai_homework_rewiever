import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    avatar_url: str | None = None
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=128)
    role: UserRole


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    is_active: bool | None = None


class ProfileUpdate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)


class UserList(BaseModel):
    items: list[UserRead]
    total: int


class StudentTeacherLinkCreate(BaseModel):
    teacher_id: uuid.UUID
    student_id: uuid.UUID
