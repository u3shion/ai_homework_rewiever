import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.job_runner import JobRunner
from tests.test_assignments import (
    create_published_assignment,
    login,
    logout,
    prepare_course,
    submit_text_answer,
)


async def test_learning_plan_generation_edit_publish_and_progress(
    client: AsyncClient,
    db: AsyncSession,
    storage,
    broker,
    learning_plan_generator,
    practice_assignment_generator,
) -> None:
    teacher, student, topic, course = await prepare_course(client, db)
    assignment, item, criterion = await create_published_assignment(
        client, course_id=str(course["id"]), topic_id=str(topic["id"])
    )
    await logout(client)
    await login(client, student.email)
    submission = await submit_text_answer(
        client,
        str(assignment["id"]),
        str(item["id"]),
        "D = 1, therefore x = 2 and x = 3.",
    )
    await logout(client)
    await login(client, teacher.email)
    review_response = await client.post(f"/api/v1/submissions/{submission['id']}/review")
    review = review_response.json()
    score = await client.put(
        f"/api/v1/reviews/{review['id']}/criteria/{criterion['id']}",
        json={"score": "4.00", "comment": "Нужна дополнительная практика."},
    )
    assert score.status_code == 200, score.text
    published_review = await client.post(f"/api/v1/reviews/{review['id']}/publish")
    assert published_review.status_code == 200, published_review.text

    queued = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/learning-plan/generate"
    )
    assert queued.status_code == 202, queued.text
    duplicate = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/learning-plan/generate"
    )
    assert duplicate.status_code == 202, duplicate.text
    assert duplicate.json()["id"] == queued.json()["id"]

    job = await JobRunner(
        db,
        storage,
        broker,
        learning_plan_generator=learning_plan_generator,
    ).run(uuid.UUID(queued.json()["id"]))
    assert job is not None
    assert job.status.value == "succeeded"
    assert learning_plan_generator.context is not None
    assert learning_plan_generator.context.topics[0].mastery_score == 40

    draft_response = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/learning-plan"
    )
    assert draft_response.status_code == 200, draft_response.text
    draft = draft_response.json()
    assert draft["status"] == "draft"
    assert draft["version"] == 1
    assert len(draft["items"]) == 2
    first_item = draft["items"][0]
    assert first_item["source"] == "ai"
    assert first_item["topic_id"] == topic["id"]

    updated = await client.patch(
        f"/api/v1/learning-plans/{draft['id']}/items/{first_item['id']}",
        json={"title": "Практика с проверкой корней"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["source"] == "teacher"
    assert updated.json()["title"] == "Практика с проверкой корней"

    manual = await client.post(
        f"/api/v1/learning-plans/{draft['id']}/items",
        json={
            "topic_id": topic["id"],
            "kind": "review",
            "title": "Повторить формулу дискриминанта",
            "description": "Записать формулу и разобрать обозначения.",
            "expected_outcome": "Формула записана без ошибок.",
            "priority": "medium",
            "estimated_minutes": 10,
            "position": 3,
        },
    )
    assert manual.status_code == 201, manual.text
    assert manual.json()["source"] == "teacher"
    deleted = await client.delete(
        f"/api/v1/learning-plans/{draft['id']}/items/{manual.json()['id']}"
    )
    assert deleted.status_code == 204, deleted.text

    await logout(client)
    await login(client, student.email)
    hidden = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/learning-plan"
    )
    assert hidden.status_code == 404
    forbidden_edit = await client.patch(
        f"/api/v1/learning-plans/{draft['id']}",
        json={"title": "Нельзя изменить"},
    )
    assert forbidden_edit.status_code == 403

    await logout(client)
    await login(client, teacher.email)
    published = await client.post(f"/api/v1/learning-plans/{draft['id']}/publish")
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    immutable = await client.patch(
        f"/api/v1/learning-plans/{draft['id']}",
        json={"title": "Позднее изменение"},
    )
    assert immutable.status_code == 409

    queued_assignment = await client.post(
        f"/api/v1/learning-plans/{draft['id']}/items/"
        f"{first_item['id']}/generate-assignment"
    )
    assert queued_assignment.status_code == 202, queued_assignment.text
    assignment_job = await JobRunner(
        db,
        storage,
        broker,
        practice_assignment_generator=practice_assignment_generator,
    ).run(uuid.UUID(queued_assignment.json()["id"]))
    assert assignment_job is not None
    assert assignment_job.status.value == "succeeded"
    assert practice_assignment_generator.context is not None
    assert practice_assignment_generator.context.mastery_score == 40
    assignment_id = assignment_job.result["assignment_id"]
    generated = await client.get(f"/api/v1/assignments/{assignment_id}/authoring")
    assert generated.status_code == 200, generated.text
    assignment = generated.json()
    assert assignment["status"] == "draft"
    assert assignment["target_student_id"] == str(student.id)
    assert assignment["source_learning_plan_item_id"] == first_item["id"]
    assert len(assignment["items"]) == 2
    assert len(assignment["criteria"]) == 3
    assert assignment["max_score"] == "10.00"
    wrong_target = await client.post(
        f"/api/v1/assignments/{assignment_id}/publish",
        json={"student_ids": []},
    )
    assert wrong_target.status_code == 400
    published_assignment = await client.post(
        f"/api/v1/assignments/{assignment_id}/publish", json={}
    )
    assert published_assignment.status_code == 200, published_assignment.text
    recipients = await client.get(f"/api/v1/assignments/{assignment_id}/authoring")
    assert [item["student"]["id"] for item in recipients.json()["recipients"]] == [
        str(student.id)
    ]

    await logout(client)
    await login(client, student.email)
    visible_assignment = await client.get(f"/api/v1/assignments/{assignment_id}")
    assert visible_assignment.status_code == 200, visible_assignment.text
    visible = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/learning-plan"
    )
    assert visible.status_code == 200, visible.text
    student_plan = visible.json()
    completed = await client.put(
        f"/api/v1/learning-plans/{student_plan['id']}/items/"
        f"{student_plan['items'][0]['id']}/status",
        json={"status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None
