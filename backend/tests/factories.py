from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User, UserRole


async def create_user(
    db: AsyncSession,
    *,
    email: str,
    password: str = "VerySecure123!",
    role: UserRole,
    full_name: str = "Test User",
    is_active: bool = True,
) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    await db.commit()
    return user
