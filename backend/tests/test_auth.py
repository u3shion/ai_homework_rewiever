from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from tests.factories import create_user


async def test_login_me_and_logout(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(
        db,
        email="student@example.com",
        role=UserRole.STUDENT,
        full_name="Mikhail Student",
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "STUDENT@example.com", "password": "VerySecure123!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "student"
    assert "edulens_session" in login.cookies

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "student@example.com"

    logout = await client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_invalid_password_does_not_create_session(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_user(db, email="teacher@example.com", role=UserRole.TEACHER)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@example.com", "password": "wrong"},
    )
    assert response.status_code == 401
    assert "edulens_session" not in response.cookies


async def test_inactive_user_cannot_login(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(
        db,
        email="blocked@example.com",
        role=UserRole.STUDENT,
        is_active=False,
    )
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "blocked@example.com", "password": "VerySecure123!"},
    )
    assert response.status_code == 401


async def test_change_password_revokes_current_session(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_user(db, email="change@example.com", role=UserRole.STUDENT)
    await client.post(
        "/api/v1/auth/login",
        json={"email": "change@example.com", "password": "VerySecure123!"},
    )

    changed = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "VerySecure123!",
            "new_password": "AnotherSecure123!",
        },
    )
    assert changed.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    relogin = await client.post(
        "/api/v1/auth/login",
        json={"email": "change@example.com", "password": "AnotherSecure123!"},
    )
    assert relogin.status_code == 200


async def test_password_reset_response_does_not_reveal_unknown_email(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unknown@example.com"},
    )
    assert response.status_code == 202
    assert response.json()["development_token"] is None
