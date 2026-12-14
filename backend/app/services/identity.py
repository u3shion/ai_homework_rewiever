import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidResetTokenError,
    RelationshipError,
)
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    normalize_email,
    verify_password,
)
from app.models.password_reset import PasswordResetToken
from app.models.session import UserSession
from app.models.student_teacher import StudentTeacher
from app.models.user import User, UserRole
from app.repositories.identity import IdentityRepository
from app.schemas.user import ProfileUpdate, UserCreate, UserUpdate
from app.services.audit import add_audit_log


@dataclass(slots=True)
class AuthContext:
    user: User
    session: UserSession


class IdentityService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = IdentityRepository(db)

    async def create_user(self, payload: UserCreate, *, actor_user_id: uuid.UUID | None) -> User:
        email = normalize_email(str(payload.email))
        if await self.repo.get_user_by_email(email):
            raise EmailAlreadyExistsError

        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role=payload.role,
        )
        self.repo.add_user(user)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor_user_id,
            action="user.created",
            target_type="user",
            target_id=str(user.id),
            details={"role": user.role.value},
        )
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise EmailAlreadyExistsError from exc
        return user

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.repo.get_user_by_email(normalize_email(email))
        if not user or not user.is_active or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError
        return user

    async def create_session(self, user: User, user_agent: str | None) -> str:
        raw_token = generate_token()
        now = datetime.now(UTC)
        self.db.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                user_agent=(user_agent or "")[:512] or None,
                expires_at=now + timedelta(days=settings.session_ttl_days),
            )
        )
        add_audit_log(
            self.db,
            actor_user_id=user.id,
            action="auth.login",
            target_type="user",
            target_id=str(user.id),
        )
        await self.db.commit()
        return raw_token

    async def get_auth_context(self, raw_token: str) -> AuthContext | None:
        result = await self.repo.get_active_auth_context(hash_token(raw_token), datetime.now(UTC))
        if not result:
            return None
        user_session, user = result
        return AuthContext(user=user, session=user_session)

    async def logout(self, raw_token: str, actor_user_id: uuid.UUID | None) -> None:
        user_session = await self.repo.get_session_by_token_hash(hash_token(raw_token))
        if user_session and user_session.revoked_at is None:
            user_session.revoked_at = datetime.now(UTC)
            add_audit_log(
                self.db,
                actor_user_id=actor_user_id,
                action="auth.logout",
                target_type="session",
                target_id=str(user_session.id),
            )
            await self.db.commit()

    async def change_password(self, user: User, current_password: str, new_password: str) -> None:
        if not verify_password(current_password, user.password_hash):
            raise InvalidCredentialsError
        user.password_hash = hash_password(new_password)
        now = datetime.now(UTC)
        await self.repo.revoke_all_user_sessions(user.id, now)
        add_audit_log(
            self.db,
            actor_user_id=user.id,
            action="auth.password_changed",
            target_type="user",
            target_id=str(user.id),
        )
        await self.db.commit()

    async def request_password_reset(self, email: str) -> str | None:
        user = await self.repo.get_user_by_email(normalize_email(email))
        if not user or not user.is_active:
            return None
        raw_token = generate_token()
        now = datetime.now(UTC)
        self.db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
            )
        )
        add_audit_log(
            self.db,
            actor_user_id=user.id,
            action="auth.password_reset_requested",
            target_type="user",
            target_id=str(user.id),
        )
        await self.db.commit()
        return raw_token

    async def confirm_password_reset(self, raw_token: str, new_password: str) -> None:
        now = datetime.now(UTC)
        reset_token = await self.repo.get_valid_reset_token(hash_token(raw_token), now)
        if not reset_token:
            raise InvalidResetTokenError
        user = await self.repo.get_user_by_id(reset_token.user_id)
        if not user or not user.is_active:
            raise InvalidResetTokenError
        user.password_hash = hash_password(new_password)
        reset_token.used_at = now
        await self.repo.revoke_all_user_sessions(user.id, now)
        add_audit_log(
            self.db,
            actor_user_id=user.id,
            action="auth.password_reset_completed",
            target_type="user",
            target_id=str(user.id),
        )
        await self.db.commit()

    async def update_user(
        self, user: User, payload: UserUpdate, *, actor_user_id: uuid.UUID
    ) -> User:
        updates = payload.model_dump(exclude_unset=True)
        if "full_name" in updates:
            user.full_name = updates["full_name"].strip()
        if "is_active" in updates:
            user.is_active = updates["is_active"]
            if not user.is_active:
                await self.repo.revoke_all_user_sessions(user.id, datetime.now(UTC))
        add_audit_log(
            self.db,
            actor_user_id=actor_user_id,
            action="user.updated",
            target_type="user",
            target_id=str(user.id),
            details={"fields": sorted(updates)},
        )
        await self.db.commit()
        return user

    async def update_profile(self, user: User, payload: ProfileUpdate) -> User:
        email = normalize_email(str(payload.email))
        existing = await self.repo.get_user_by_email(email)
        if existing and existing.id != user.id:
            raise EmailAlreadyExistsError
        user.email = email
        user.full_name = payload.full_name.strip()
        add_audit_log(
            self.db,
            actor_user_id=user.id,
            action="user.profile_updated",
            target_type="user",
            target_id=str(user.id),
            details={"fields": ["email", "full_name"]},
        )
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise EmailAlreadyExistsError from exc
        return user

    async def link_teacher_student(
        self,
        teacher_id: uuid.UUID,
        student_id: uuid.UUID,
        *,
        actor_user_id: uuid.UUID,
    ) -> StudentTeacher:
        teacher = await self.repo.get_user_by_id(teacher_id)
        student = await self.repo.get_user_by_id(student_id)
        if not teacher or teacher.role is not UserRole.TEACHER:
            raise RelationshipError("teacher_id does not belong to a teacher")
        if not student or student.role is not UserRole.STUDENT:
            raise RelationshipError("student_id does not belong to a student")
        existing = await self.repo.get_relationship(teacher_id, student_id)
        if existing:
            return existing
        relationship = StudentTeacher(
            teacher_id=teacher_id,
            student_id=student_id,
            created_by_id=actor_user_id,
        )
        self.db.add(relationship)
        add_audit_log(
            self.db,
            actor_user_id=actor_user_id,
            action="relationship.teacher_student_created",
            target_type="student_teacher",
            target_id=f"{teacher_id}:{student_id}",
        )
        await self.db.commit()
        return relationship

    async def unlink_teacher_student(
        self,
        teacher_id: uuid.UUID,
        student_id: uuid.UUID,
        *,
        actor_user_id: uuid.UUID,
    ) -> bool:
        relationship = await self.repo.get_relationship(teacher_id, student_id)
        if not relationship:
            return False
        await self.db.delete(relationship)
        add_audit_log(
            self.db,
            actor_user_id=actor_user_id,
            action="relationship.teacher_student_deleted",
            target_type="student_teacher",
            target_id=f"{teacher_id}:{student_id}",
        )
        await self.db.commit()
        return True
