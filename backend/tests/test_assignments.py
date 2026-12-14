import hashlib
import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from app.services.job_runner import JobRunner
from tests.factories import create_user


async def login(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "VerySecure123!"},
    )
    assert response.status_code == 200, response.text


async def logout(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/auth/logout")).status_code == 200


async def prepare_course(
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
    subject_response = await client.post(
        "/api/v1/subjects",
        json={"name": "Algebra", "owner_id": str(teacher.id)},
    )
    assert subject_response.status_code == 201, subject_response.text
    subject = subject_response.json()
    topic_response = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={"title": "Quadratic equations"},
    )
    assert topic_response.status_code == 201, topic_response.text
    topic = topic_response.json()
    course_response = await client.post(
        "/api/v1/courses",
        json={
            "subject_id": subject["id"],
            "teacher_id": str(teacher.id),
            "title": "Algebra · grade 8",
        },
    )
    assert course_response.status_code == 201, course_response.text
    course = course_response.json()
    enrolled = await client.post(f"/api/v1/courses/{course['id']}/students/{student.id}")
    assert enrolled.status_code == 201, enrolled.text
    await logout(client)
    await login(client, teacher.email)
    return teacher, student, topic, course


async def create_published_assignment(
    client: AsyncClient,
    *,
    course_id: str,
    topic_id: str,
    max_attempts: int = 2,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    assignment_response = await client.post(
        "/api/v1/assignments",
        json={
            "course_id": course_id,
            "title": "Quadratic equations",
            "description": "Solve the equation and explain the method.",
            "max_score": "10.00",
            "max_attempts": max_attempts,
            "topic_ids": [topic_id],
        },
    )
    assert assignment_response.status_code == 201, assignment_response.text
    assignment = assignment_response.json()
    item_response = await client.post(
        f"/api/v1/assignments/{assignment['id']}/items",
        json={
            "item_type": "text",
            "title": "Solve x² − 5x + 6 = 0",
            "prompt": "Write the full solution.",
            "position": 1,
            "max_score": "10.00",
            "reference_answer": {"text": "x = 2 or x = 3"},
        },
    )
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()
    criterion_response = await client.post(
        f"/api/v1/assignments/{assignment['id']}/criteria",
        json={
            "item_id": item["id"],
            "title": "Correct solution",
            "description": "The method and roots are correct.",
            "guidance": "Check the discriminant and both roots.",
            "position": 1,
            "max_score": "10.00",
        },
    )
    assert criterion_response.status_code == 201, criterion_response.text
    criterion = criterion_response.json()
    publish = await client.post(f"/api/v1/assignments/{assignment['id']}/publish", json={})
    assert publish.status_code == 200, publish.text
    assignment = publish.json()
    return assignment, item, criterion


async def test_assignment_list_includes_course_title(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, student, topic, course = await prepare_course(client, db)
    assignment, _, _ = await create_published_assignment(
        client, course_id=str(course["id"]), topic_id=str(topic["id"])
    )

    teacher_list = await client.get("/api/v1/assignments")
    assert teacher_list.status_code == 200, teacher_list.text
    teacher_item = next(item for item in teacher_list.json() if item["id"] == assignment["id"])
    assert teacher_item["course_title"] == course["title"]

    await logout(client)
    await login(client, student.email)
    student_list = await client.get("/api/v1/assignments")
    assert student_list.status_code == 200, student_list.text
    student_item = next(item for item in student_list.json() if item["id"] == assignment["id"])
    assert student_item["course_title"] == course["title"]


async def submit_text_answer(
    client: AsyncClient, assignment_id: str, item_id: str, text: str
) -> dict[str, object]:
    submission_response = await client.post(f"/api/v1/assignments/{assignment_id}/submissions")
    assert submission_response.status_code == 201, submission_response.text
    submission = submission_response.json()
    answer = await client.put(
        f"/api/v1/submissions/{submission['id']}/answers/{item_id}",
        json={"content": {"text": text}},
    )
    assert answer.status_code == 200, answer.text
    submitted = await client.post(f"/api/v1/submissions/{submission['id']}/submit")
    assert submitted.status_code == 200, submitted.text
    return submitted.json()


async def test_teacher_can_archive_assignment_manually(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, _, topic, course = await prepare_course(client, db)
    assignment, _, _ = await create_published_assignment(
        client, course_id=str(course["id"]), topic_id=str(topic["id"])
    )

    archived = await client.post(f"/api/v1/assignments/{assignment['id']}/archive")

    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"
    assert archived.json()["closed_at"] is not None


async def test_course_criterion_library_search_and_usage(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, _, topic, course = await prepare_course(client, db)
    created = await client.post(
        f"/api/v1/courses/{course['id']}/criteria",
        json={
            "title": "Correct reasoning",
            "description": "The solution is logically complete.",
            "guidance": "Check every transition.",
            "max_score": "5.00",
        },
    )
    assert created.status_code == 201, created.text
    library_criterion = created.json()
    for index in range(5):
        response = await client.post(
            f"/api/v1/courses/{course['id']}/criteria",
            json={"title": f"Criterion {index}", "max_score": "1.00"},
        )
        assert response.status_code == 201, response.text

    popular = await client.get(f"/api/v1/courses/{course['id']}/criteria")
    assert popular.status_code == 200, popular.text
    assert len(popular.json()) == 5

    assignment_response = await client.post(
        "/api/v1/assignments",
        json={
            "course_id": course["id"],
            "title": "Library criterion assignment",
            "max_score": "5.00",
            "topic_ids": [topic["id"]],
        },
    )
    assert assignment_response.status_code == 201, assignment_response.text
    assignment = assignment_response.json()
    item_response = await client.post(
        f"/api/v1/assignments/{assignment['id']}/items",
        json={
            "item_type": "text",
            "title": "Explain the solution",
            "prompt": "Give a complete explanation.",
            "max_score": "5.00",
        },
    )
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()
    criterion_response = await client.post(
        f"/api/v1/assignments/{assignment['id']}/criteria",
        json={
            "item_id": item["id"],
            "library_criterion_id": library_criterion["id"],
            "title": "Ignored snapshot title",
            "max_score": "1.00",
        },
    )
    assert criterion_response.status_code == 201, criterion_response.text
    criterion = criterion_response.json()
    assert criterion["library_criterion_id"] == library_criterion["id"]
    assert criterion["title"] == "Correct reasoning"
    assert criterion["max_score"] == "5.00"

    search = await client.get(
        f"/api/v1/courses/{course['id']}/criteria",
        params={"query": "reason", "limit": 5},
    )
    assert search.status_code == 200, search.text
    assert [item["title"] for item in search.json()] == ["Correct reasoning"]
    assert search.json()[0]["usage_count"] == 1


async def test_complete_manual_review_flow(client: AsyncClient, db: AsyncSession) -> None:
    teacher, student, topic, course = await prepare_course(client, db)
    assignment, item, criterion = await create_published_assignment(
        client, course_id=str(course["id"]), topic_id=str(topic["id"])
    )
    immutable = await client.patch(
        f"/api/v1/assignments/{assignment['id']}", json={"title": "Changed"}
    )
    assert immutable.status_code == 409

    await logout(client)
    await login(client, student.email)
    details = await client.get(f"/api/v1/assignments/{assignment['id']}")
    assert details.status_code == 200, details.text
    assert "reference_answer" not in details.json()["items"][0]
    assert "guidance" not in details.json()["criteria"][0]
    submission = await submit_text_answer(
        client,
        str(assignment["id"]),
        str(item["id"]),
        "D = 1, therefore x = 2 and x = 3.",
    )
    locked = await client.put(
        f"/api/v1/submissions/{submission['id']}/answers/{item['id']}",
        json={"content": {"text": "Changed after submit"}},
    )
    assert locked.status_code == 409

    await logout(client)
    await login(client, teacher.email)
    review_response = await client.post(f"/api/v1/submissions/{submission['id']}/review")
    assert review_response.status_code == 201, review_response.text
    review = review_response.json()
    score = await client.put(
        f"/api/v1/reviews/{review['id']}/criteria/{criterion['id']}",
        json={"score": "9.00", "comment": "The method is correct."},
    )
    assert score.status_code == 200, score.text
    comment = await client.post(
        f"/api/v1/reviews/{review['id']}/comments",
        json={
            "item_id": item["id"],
            "kind": "suggestion",
            "body": "Show the substitution check next time.",
            "anchor": {"field": "text", "start": 0, "end": 5},
        },
    )
    assert comment.status_code == 201, comment.text
    summary = await client.patch(
        f"/api/v1/reviews/{review['id']}",
        json={"summary": "Good work. Add a final check."},
    )
    assert summary.status_code == 200
    published = await client.post(f"/api/v1/reviews/{review['id']}/publish")
    assert published.status_code == 200, published.text
    assert published.json()["total_score"] == "9.00"
    archived_assignment = await client.get(f"/api/v1/assignments/{assignment['id']}")
    assert archived_assignment.status_code == 200, archived_assignment.text
    assert archived_assignment.json()["status"] == "archived"

    await logout(client)
    await login(client, student.email)
    visible_review = await client.get(f"/api/v1/submissions/{submission['id']}/review")
    assert visible_review.status_code == 200, visible_review.text
    assert visible_review.json()["summary"] == "Good work. Add a final check."
    assert visible_review.json()["comments"][0]["status"] == "accepted"

    mastery = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/mastery"
    )
    assert mastery.status_code == 200, mastery.text
    profile = mastery.json()
    assert profile["overall_score"] == 90
    assert profile["overall_confidence"] >= 0.9
    assert profile["topics"][0]["topic_id"] == topic["id"]
    assert profile["topics"][0]["mastery_score"] == 90
    assert profile["topics"][0]["homework_evidence_count"] == 1
    assert profile["topics"][0]["lesson_evidence_count"] == 0
    assert profile["topics"][0]["evidence"][0]["source"] == "homework_review"


async def test_ai_review_draft_is_applied_to_manual_review(
    client: AsyncClient,
    db: AsyncSession,
    storage,
    broker,
    ai_reviewer,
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
    assert (
        await client.get(f"/api/v1/submissions/{submission['id']}/ai-review")
    ).status_code == 403

    await logout(client)
    await login(client, teacher.email)
    queued = await client.post(f"/api/v1/submissions/{submission['id']}/ai-review")
    assert queued.status_code == 202, queued.text
    job = await JobRunner(
        db,
        storage,
        broker,
        ai_reviewer=ai_reviewer,
    ).run(uuid.UUID(queued.json()["id"]))
    assert job is not None
    assert job.status.value == "succeeded"
    assert ai_reviewer.context is not None
    assert ai_reviewer.context.items[0].reference_answer == {
        "text": "x = 2 or x = 3"
    }
    assert ai_reviewer.context.criteria[0].guidance == (
        "Check the discriminant and both roots."
    )

    draft_response = await client.get(
        f"/api/v1/submissions/{submission['id']}/ai-review"
    )
    assert draft_response.status_code == 200, draft_response.text
    draft = draft_response.json()
    assert draft["status"] == "draft"
    assert draft["model_name"] == "test-review-model"
    assert draft["suggested_total_score"] == "8.50"
    assert draft["criterion_assessments"][0]["criterion_id"] == criterion["id"]
    assert draft["findings"][0]["answer_id"] is not None

    applied_response = await client.post(
        f"/api/v1/submissions/{submission['id']}/ai-review/apply"
    )
    assert applied_response.status_code == 200, applied_response.text
    applied = applied_response.json()
    assert applied["total_score"] == "8.50"
    assert applied["scores"][0]["criterion_id"] == criterion["id"]
    assert applied["comments"][0]["source"] == "ai"
    assert applied["comments"][0]["status"] == "draft"
    assert applied["comments"][0]["author_user_id"] is None

    applied_again = await client.post(
        f"/api/v1/submissions/{submission['id']}/ai-review/apply"
    )
    assert applied_again.status_code == 200, applied_again.text
    assert len(applied_again.json()["comments"]) == 1


async def test_changes_requested_reopens_same_submission(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher, student, topic, course = await prepare_course(client, db)
    assignment, item, _ = await create_published_assignment(
        client,
        course_id=str(course["id"]),
        topic_id=str(topic["id"]),
        max_attempts=2,
    )
    await logout(client)
    await login(client, student.email)
    first = await submit_text_answer(
        client, str(assignment["id"]), str(item["id"]), "Incomplete solution"
    )
    await logout(client)
    await login(client, teacher.email)
    review = await client.post(f"/api/v1/submissions/{first['id']}/review")
    assert review.status_code == 201
    requested = await client.post(f"/api/v1/reviews/{review.json()['id']}/request-changes")
    assert requested.status_code == 200, requested.text

    await logout(client)
    await login(client, student.email)
    reopened = await client.get(f"/api/v1/submissions/{first['id']}")
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "draft"

    updated = await client.put(
        f"/api/v1/submissions/{first['id']}/answers/{item['id']}",
        json={"content": {"text": "Corrected solution"}},
    )
    assert updated.status_code == 200, updated.text
    resubmitted = await client.post(f"/api/v1/submissions/{first['id']}/submit")
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["id"] == first["id"]

    works = await client.get(f"/api/v1/assignments/{assignment['id']}/my-submissions")
    assert works.status_code == 200
    assert [(work["id"], work["status"]) for work in works.json()] == [
        (first["id"], "submitted"),
    ]


async def test_outsider_cannot_read_assignment_or_submission(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, student, topic, course = await prepare_course(client, db)
    outsider = await create_user(db, email="outsider@example.com", role=UserRole.STUDENT)
    assignment, item, _ = await create_published_assignment(
        client, course_id=str(course["id"]), topic_id=str(topic["id"])
    )
    await logout(client)
    await login(client, student.email)
    submission = await submit_text_answer(client, str(assignment["id"]), str(item["id"]), "Answer")
    await logout(client)
    await login(client, outsider.email)
    assert (await client.get(f"/api/v1/assignments/{assignment['id']}")).status_code == 403
    assert (await client.get(f"/api/v1/submissions/{submission['id']}")).status_code == 403


async def test_student_uploads_downloads_and_deletes_real_attachment(
    client: AsyncClient, db: AsyncSession
) -> None:
    _, student, topic, course = await prepare_course(client, db)
    assignment_response = await client.post(
        "/api/v1/assignments",
        json={
            "course_id": course["id"],
            "title": "Written solution",
            "max_score": "5.00",
            "topic_ids": [topic["id"]],
        },
    )
    assert assignment_response.status_code == 201, assignment_response.text
    assignment = assignment_response.json()
    item_response = await client.post(
        f"/api/v1/assignments/{assignment['id']}/items",
        json={
            "item_type": "file",
            "title": "Attach the solution",
            "prompt": "Upload a text file with your solution.",
            "position": 1,
            "max_score": "5.00",
        },
    )
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()
    assert (
        await client.post(f"/api/v1/assignments/{assignment['id']}/publish", json={})
    ).status_code == 200

    await logout(client)
    await login(client, student.email)
    submission_response = await client.post(f"/api/v1/assignments/{assignment['id']}/submissions")
    assert submission_response.status_code == 201, submission_response.text
    submission = submission_response.json()
    answer_response = await client.put(
        f"/api/v1/submissions/{submission['id']}/answers/{item['id']}",
        json={"content": {}},
    )
    assert answer_response.status_code == 200, answer_response.text
    answer = answer_response.json()
    contents = b"x^2 - 5x + 6 = (x - 2)(x - 3)"
    upload = await client.post(
        f"/api/v1/submissions/{submission['id']}/attachments",
        data={"answer_id": answer["id"]},
        files={"file": ("solution.txt", contents, "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    attachment = upload.json()
    assert attachment["size_bytes"] == len(contents)
    assert attachment["checksum_sha256"] == hashlib.sha256(contents).hexdigest()

    downloaded = await client.get(
        f"/api/v1/submissions/{submission['id']}/attachments/{attachment['id']}/download"
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content == contents
    assert "solution.txt" in downloaded.headers["content-disposition"]

    deleted = await client.delete(
        f"/api/v1/submissions/{submission['id']}/attachments/{attachment['id']}"
    )
    assert deleted.status_code == 204, deleted.text
    missing = await client.get(
        f"/api/v1/submissions/{submission['id']}/attachments/{attachment['id']}/download"
    )
    assert missing.status_code == 404
