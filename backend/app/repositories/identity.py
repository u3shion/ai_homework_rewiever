import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.password_reset import PasswordResetToken
from app.models.session import UserSession
from app.models.student_teacher import StudentTeacher
from app.models.user import User, UserRole


class IdentityRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.db.get(User, user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        return await self.db.scalar(select(User).where(User.email == email))

    async def list_users(
        self, *, role: UserRole | None, offset: int, limit: int
    ) -> tuple[list[User], int]:
        filters = [User.role == role] if role else []
        total = await self.db.scalar(select(func.count(User.id)).where(*filters))
        result = await self.db.scalars(
            select(User)
            .where(*filters)
            .order_by(User.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result), int(total or 0)

    def add_user(self, user: User) -> None:
        self.db.add(user)

    async def get_active_auth_context(
        self, token_hash: str, now: datetime
    ) -> tuple[UserSession, User] | None:
        result = await self.db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                User.is_active.is_(True),
            )
        )
        row = result.first()
        return (row[0], row[1]) if row else None

    async def get_session_by_token_hash(self, token_hash: str) -> UserSession | None:
        return await self.db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))

    async def revoke_all_user_sessions(self, user_id: uuid.UUID, now: datetime) -> None:
        sessions = await self.db.scalars(
            select(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
        )
        for session in sessions:
            session.revoked_at = now

    async def get_valid_reset_token(
        self, token_hash: str, now: datetime
    ) -> PasswordResetToken | None:
        return await self.db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
        )

    async def get_relationship(
        self, teacher_id: uuid.UUID, student_id: uuid.UUID
    ) -> StudentTeacher | None:
        return await self.db.get(StudentTeacher, (teacher_id, student_id))

    async def list_teacher_students(self, teacher_id: uuid.UUID) -> list[User]:
        result = await self.db.scalars(
            select(User)
            .join(StudentTeacher, StudentTeacher.student_id == User.id)
            .where(StudentTeacher.teacher_id == teacher_id, User.is_active.is_(True))
            .order_by(User.full_name)
        )
        return list(result)
