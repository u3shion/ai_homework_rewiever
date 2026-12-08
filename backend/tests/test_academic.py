from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from tests.factories import create_user


async def login(client: AsyncClient, email: str, password: str = "VerySecure123!") -> None:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


async def logout(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/auth/logout")).status_code == 200


async def create_subject(client: AsyncClient, *, owner_id: str | None = None) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Algebra",
        "description": "School algebra",
        "color": "#5267E8",
    }
    if owner_id:
        payload["owner_id"] = owner_id
    response = await client.post("/api/v1/subjects", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def prepare_admin_course(
    client: AsyncClient, db: AsyncSession
) -> tuple[User, User, dict[str, object], dict[str, object]]:
    await create_user(db, email="admin@example.com", role=UserRole.ADMIN)
    teacher = await create_user(
        db,
        email="teacher@example.com",
        role=UserRole.TEACHER,
        full_name="Anna Teacher",
    )
    student = await create_user(
        db,
        email="student@example.com",
        role=UserRole.STUDENT,
        full_name="Mikhail Student",
    )
    await login(client, "admin@example.com")
    subject = await create_subject(client, owner_id=str(teacher.id))
    course_response = await client.post(
        "/api/v1/courses",
        json={
            "subject_id": subject["id"],
            "teacher_id": str(teacher.id),
            "title": "Algebra · grade 8",
            "starts_on": "2026-12-01",
            "ends_on": "2027-05-31",
        },
    )
    assert course_response.status_code == 201, course_response.text
    course = course_response.json()
    enrolled = await client.post(f"/api/v1/courses/{course['id']}/students/{student.id}")
    assert enrolled.status_code == 201, enrolled.text
    return teacher, student, subject, course


async def test_teacher_creates_subject_and_topic_hierarchy(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher = await create_user(db, email="teacher@example.com", role=UserRole.TEACHER)
    other_teacher = await create_user(db, email="other@example.com", role=UserRole.TEACHER)
    await login(client, teacher.email)
    subject = await create_subject(client)

    root = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={"title": "Quadratic equations", "position": 1},
    )
    assert root.status_code == 201, root.text
    child = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={
            "title": "Discriminant",
            "parent_id": root.json()["id"],
            "position": 2,
        },
    )
    assert child.status_code == 201, child.text

    topics = await client.get(f"/api/v1/subjects/{subject['id']}/topics")
    assert topics.status_code == 200
    assert [topic["title"] for topic in topics.json()] == [
        "Quadratic equations",
        "Discriminant",
    ]

    await logout(client)
    await login(client, other_teacher.email)
    forbidden = await client.patch(f"/api/v1/subjects/{subject['id']}", json={"name": "Changed"})
    assert forbidden.status_code == 403


async def test_admin_enrolls_student_and_student_sees_only_their_course(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, student, _, course = await prepare_admin_course(client, db)
    other_student = await create_user(db, email="other-student@example.com", role=UserRole.STUDENT)

    await logout(client)
    await login(client, student.email)
    courses = await client.get("/api/v1/courses")
    assert courses.status_code == 200
    assert [item["id"] for item in courses.json()] == [course["id"]]

    await logout(client)
    await login(client, other_student.email)
    assert (await client.get(f"/api/v1/courses/{course['id']}")).status_code == 403
    assert (await client.get("/api/v1/courses")).json() == []


async def test_teacher_cannot_enroll_unassigned_student(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher = await create_user(db, email="teacher@example.com", role=UserRole.TEACHER)
    student = await create_user(db, email="student@example.com", role=UserRole.STUDENT)
    await login(client, teacher.email)
    subject = await create_subject(client)
    course = await client.post(
        "/api/v1/courses",
        json={"subject_id": subject["id"], "title": "Private algebra"},
    )
    assert course.status_code == 201

    response = await client.post(f"/api/v1/courses/{course.json()['id']}/students/{student.id}")
    assert response.status_code == 403


async def test_lesson_snapshot_details_and_lifecycle(client: AsyncClient, db: AsyncSession) -> None:
    teacher, student, subject, course = await prepare_admin_course(client, db)
    topic_response = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={"title": "Quadratic equations", "position": 1},
    )
    assert topic_response.status_code == 201
    topic = topic_response.json()
    start = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Quadratic equations",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
            "topic_ids": [topic["id"]],
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson = lesson_response.json()
    item = await client.post(
        f"/api/v1/lessons/{lesson['id']}/plan-items",
        json={"title": "Review the formula", "position": 1},
    )
    assert item.status_code == 201, item.text

    await logout(client)
    await login(client, student.email)
    details = await client.get(f"/api/v1/lessons/{lesson['id']}")
    assert details.status_code == 200, details.text
    assert details.json()["topics"][0]["topic"]["id"] == topic["id"]
    assert details.json()["plan_items"][0]["title"] == "Review the formula"
    assert {participant["user"]["email"] for participant in details.json()["participants"]} == {
        teacher.email,
        student.email,
    }

    await logout(client)
    await login(client, teacher.email)
    invalid_complete = await client.post(f"/api/v1/lessons/{lesson['id']}/complete")
    assert invalid_complete.status_code == 409
    started = await client.post(f"/api/v1/lessons/{lesson['id']}/start")
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    completed = await client.post(f"/api/v1/lessons/{lesson['id']}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["actual_ended_at"] is not None


async def test_lesson_schedule_is_filtered_by_participant(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, student, _, course = await prepare_admin_course(client, db)
    outsider = await create_user(db, email="outsider@example.com", role=UserRole.STUDENT)
    start = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    lesson = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Scheduled lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert lesson.status_code == 201

    await logout(client)
    await login(client, student.email)
    schedule = await client.get(
        "/api/v1/lessons",
        params={
            "starts_from": (start - timedelta(days=1)).isoformat(),
            "starts_to": (start + timedelta(days=1)).isoformat(),
        },
    )
    assert schedule.status_code == 200
    assert [item["id"] for item in schedule.json()] == [lesson.json()["id"]]

    await logout(client)
    await login(client, outsider.email)
    assert (await client.get("/api/v1/lessons")).json() == []


async def test_scheduled_lesson_participants_follow_course_enrollment(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_user(db, email="admin@example.com", role=UserRole.ADMIN)
    teacher = await create_user(db, email="teacher@example.com", role=UserRole.TEACHER)
    student = await create_user(db, email="student@example.com", role=UserRole.STUDENT)
    await login(client, "admin@example.com")
    subject = await create_subject(client, owner_id=str(teacher.id))
    course_response = await client.post(
        "/api/v1/courses",
        json={
            "subject_id": subject["id"],
            "teacher_id": str(teacher.id),
            "title": "Future course",
        },
    )
    assert course_response.status_code == 201
    course = course_response.json()
    start = datetime(2026, 12, 20, 15, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Future lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert lesson_response.status_code == 201
    lesson_id = lesson_response.json()["id"]

    enrolled = await client.post(f"/api/v1/courses/{course['id']}/students/{student.id}")
    assert enrolled.status_code == 201
    await logout(client)
    await login(client, student.email)
    assert (await client.get(f"/api/v1/lessons/{lesson_id}")).status_code == 200

    await logout(client)
    await login(client, "admin@example.com")
    removed = await client.delete(f"/api/v1/courses/{course['id']}/students/{student.id}")
    assert removed.status_code == 204
    await logout(client)
    await login(client, student.email)
    assert (await client.get(f"/api/v1/lessons/{lesson_id}")).status_code == 403
    assert (await client.get("/api/v1/lessons")).json() == []
