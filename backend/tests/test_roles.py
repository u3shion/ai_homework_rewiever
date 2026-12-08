from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from tests.factories import create_user


async def login(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "VerySecure123!"},
    )
    assert response.status_code == 200


async def test_teacher_cannot_use_admin_routes(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, email="teacher@example.com", role=UserRole.TEACHER)
    await login(client, "teacher@example.com")

    response = await client.get("/api/v1/admin/users")
    assert response.status_code == 403


async def test_admin_creates_users_and_links_teacher_to_student(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_user(db, email="admin@example.com", role=UserRole.ADMIN)
    teacher = await create_user(
        db,
        email="teacher@example.com",
        role=UserRole.TEACHER,
        full_name="Anna Teacher",
    )
    await login(client, "admin@example.com")

    created = await client.post(
        "/api/v1/admin/users",
        json={
            "email": "student@example.com",
            "full_name": "Mikhail Student",
            "password": "StudentSecure123!",
            "role": "student",
        },
    )
    assert created.status_code == 201
    student_id = created.json()["id"]

    linked = await client.post(
        "/api/v1/admin/teacher-student-links",
        json={"teacher_id": str(teacher.id), "student_id": student_id},
    )
    assert linked.status_code == 201

    await client.post("/api/v1/auth/logout")
    await login(client, "teacher@example.com")
    students = await client.get("/api/v1/teachers/me/students")
    assert students.status_code == 200
    assert [item["email"] for item in students.json()] == ["student@example.com"]


async def test_admin_cannot_link_users_with_wrong_roles(
    client: AsyncClient, db: AsyncSession
) -> None:
    admin = await create_user(db, email="admin@example.com", role=UserRole.ADMIN)
    student = await create_user(db, email="student@example.com", role=UserRole.STUDENT)
    await login(client, "admin@example.com")

    response = await client.post(
        "/api/v1/admin/teacher-student-links",
        json={"teacher_id": str(admin.id), "student_id": str(student.id)},
    )
    assert response.status_code == 400
