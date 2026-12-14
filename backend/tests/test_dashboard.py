import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemKind,
    LearningPlanItemSource,
    LearningPlanPriority,
    LearningPlanStatus,
)
from tests.test_assignments import (
    create_published_assignment,
    login,
    logout,
    prepare_course,
    submit_text_answer,
)


async def test_student_and_teacher_dashboards(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher, student, topic, course = await prepare_course(client, db)
    activated = await client.patch(
        f"/api/v1/courses/{course['id']}",
        json={"status": "active"},
    )
    assert activated.status_code == 200, activated.text
    start = datetime.now(UTC) + timedelta(days=1)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Discriminant practice",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
            "topic_ids": [topic["id"]],
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson = lesson_response.json()

    board_response = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        json={"title": "Algebra notes", "initial_state": {"elements": []}},
    )
    assert board_response.status_code == 201, board_response.text

    assignment, item, _criterion = await create_published_assignment(
        client,
        course_id=str(course["id"]),
        topic_id=str(topic["id"]),
    )
    plan = LearningPlan(
        course_id=uuid.UUID(str(course["id"])),
        student_id=student.id,
        version=1,
        status=LearningPlanStatus.PUBLISHED,
        title="Personal algebra plan",
        summary="Practice weak topics.",
        objective="Solve quadratic equations reliably.",
        provider="test",
        model_name="test",
        prompt_version="test-v1",
        source_snapshot={},
        limitations=[],
        published_at=datetime.now(UTC),
        published_by_id=teacher.id,
    )
    db.add(plan)
    await db.flush()
    plan_item = LearningPlanItem(
        plan_id=plan.id,
        topic_id=uuid.UUID(str(topic["id"])),
        kind=LearningPlanItemKind.PRACTICE,
        source=LearningPlanItemSource.TEACHER,
        title="Practice the discriminant",
        description="Solve five equations.",
        expected_outcome="Five correct solutions.",
        priority=LearningPlanPriority.HIGH,
        estimated_minutes=25,
        position=1,
    )
    db.add(plan_item)
    await db.commit()

    teacher_cannot_open_student = await client.get("/api/v1/dashboard/student")
    assert teacher_cannot_open_student.status_code == 403

    await logout(client)
    await login(client, student.email)
    student_response = await client.get("/api/v1/dashboard/student")
    assert student_response.status_code == 200, student_response.text
    student_dashboard = student_response.json()
    assert student_dashboard["student_id"] == str(student.id)
    assert student_dashboard["summary"] == {
        "course_count": 1,
        "upcoming_lesson_count": 1,
        "pending_assignment_count": 1,
        "overdue_assignment_count": 0,
        "learning_plan_item_count": 1,
    }
    assert student_dashboard["courses"][0]["board_count"] == 1
    assert student_dashboard["courses"][0]["pending_assignment_count"] == 1
    assert student_dashboard["upcoming_lessons"][0]["id"] == lesson["id"]
    assert student_dashboard["assignments"][0]["id"] == assignment["id"]
    assert student_dashboard["learning_plan_items"][0]["id"] == str(plan_item.id)

    student_cannot_open_teacher = await client.get("/api/v1/dashboard/teacher")
    assert student_cannot_open_teacher.status_code == 403
    submission = await submit_text_answer(
        client,
        str(assignment["id"]),
        str(item["id"]),
        "D = 1, therefore x = 2 and x = 3.",
    )

    await logout(client)
    await login(client, teacher.email)
    teacher_response = await client.get("/api/v1/dashboard/teacher")
    assert teacher_response.status_code == 200, teacher_response.text
    teacher_dashboard = teacher_response.json()
    assert teacher_dashboard["teacher_id"] == str(teacher.id)
    assert teacher_dashboard["summary"] == {
        "course_count": 1,
        "student_count": 1,
        "upcoming_lesson_count": 1,
        "review_queue_count": 1,
    }
    course_card = teacher_dashboard["courses"][0]
    assert course_card["student_count"] == 1
    assert course_card["board_count"] == 1
    assert course_card["review_queue_count"] == 1
    review_item = teacher_dashboard["review_queue"][0]
    assert review_item["submission_id"] == submission["id"]
    assert review_item["student_id"] == str(student.id)
