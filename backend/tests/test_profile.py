from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from tests.conftest import InMemoryObjectStorage
from tests.factories import create_user


async def login(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "VerySecure123!"},
    )
    assert response.status_code == 200, response.text


async def test_user_updates_own_profile(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(
        db,
        email="profile@example.com",
        role=UserRole.STUDENT,
        full_name="Old Name",
    )
    await login(client, "profile@example.com")

    response = await client.patch(
        "/api/v1/users/me",
        json={"email": "UPDATED@example.com", "full_name": "Mikhail Sokolov"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["email"] == "updated@example.com"
    assert response.json()["full_name"] == "Mikhail Sokolov"
    me = await client.get("/api/v1/auth/me")
    assert me.json()["user"]["full_name"] == "Mikhail Sokolov"


async def test_profile_email_must_be_unique(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, email="taken@example.com", role=UserRole.TEACHER)
    await create_user(db, email="owner@example.com", role=UserRole.STUDENT)
    await login(client, "owner@example.com")

    response = await client.patch(
        "/api/v1/users/me",
        json={"email": "taken@example.com", "full_name": "Profile Owner"},
    )

    assert response.status_code == 409


async def test_user_uploads_and_deletes_avatar(
    client: AsyncClient,
    db: AsyncSession,
    storage: InMemoryObjectStorage,
) -> None:
    user = await create_user(db, email="avatar@example.com", role=UserRole.STUDENT)
    await login(client, "avatar@example.com")

    uploaded = await client.post(
        "/api/v1/users/me/avatar",
        files={"file": ("avatar.png", b"fake-png-content", "image/png")},
    )

    assert uploaded.status_code == 200, uploaded.text
    avatar_url = uploaded.json()["avatar_url"]
    assert avatar_url.startswith(f"/api/v1/users/{user.id}/avatar?v=")
    assert len(storage.objects) == 1
    downloaded = await client.get(avatar_url)
    assert downloaded.status_code == 200
    assert downloaded.content == b"fake-png-content"
    assert downloaded.headers["content-type"] == "image/png"

    deleted = await client.delete("/api/v1/users/me/avatar")
    assert deleted.status_code == 204
    assert storage.objects == {}
    assert (await client.get(avatar_url)).status_code == 404
