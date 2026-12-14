import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from app.services.job_runner import JobRunner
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
    assert courses.json() == []
    assert (await client.get(f"/api/v1/courses/{course['id']}")).status_code == 403

    await logout(client)
    await login(client, "admin@example.com")
    activated = await client.patch(
        f"/api/v1/courses/{course['id']}", json={"status": "active"}
    )
    assert activated.status_code == 200, activated.text

    await logout(client)
    await login(client, student.email)
    courses = await client.get("/api/v1/courses")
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


async def test_student_sees_completed_lesson_from_draft_course_in_history(
    client: AsyncClient, db: AsyncSession
) -> None:
    _teacher, student, _subject, course = await prepare_admin_course(client, db)
    start = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    created = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Completed algebra lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    lesson_id = created.json()["id"]

    await logout(client)
    await login(client, student.email)
    assert (await client.get("/api/v1/lessons")).json() == []

    await logout(client)
    await login(client, "admin@example.com")
    assert (await client.post(f"/api/v1/lessons/{lesson_id}/start")).status_code == 200
    assert (await client.post(f"/api/v1/lessons/{lesson_id}/complete")).status_code == 200

    await logout(client)
    await login(client, student.email)
    listed = await client.get("/api/v1/lessons")
    assert listed.status_code == 200, listed.text
    assert [lesson["id"] for lesson in listed.json()] == [lesson_id]


async def test_lesson_livekit_room_is_created_once_and_participants_receive_tokens(
    client: AsyncClient,
    db: AsyncSession,
    video_call_gateway,
) -> None:
    _, student, _, course = await prepare_admin_course(client, db)
    start = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "LiveKit lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson_id = lesson_response.json()["id"]

    first = await client.post(f"/api/v1/lessons/{lesson_id}/video-call")
    second = await client.post(f"/api/v1/lessons/{lesson_id}/video-call")
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json() == second.json()
    assert first.json()["provider"] == "livekit"
    assert first.json()["join_url"] == "ws://livekit.test:7880"
    assert first.json()["external_id"] == f"lesson-{lesson_id}"

    await logout(client)
    await login(client, student.email)
    details = await client.get(f"/api/v1/lessons/{lesson_id}")
    assert details.status_code == 200, details.text
    assert details.json()["video_call"] == first.json()
    token = await client.post(f"/api/v1/lessons/{lesson_id}/video-call/token")
    assert token.status_code == 200, token.text
    assert token.json()["provider"] == "livekit"
    assert token.json()["server_url"] == "ws://livekit.test:7880"
    assert token.json()["room_name"] == f"lesson-{lesson_id}"
    assert token.json()["token"].startswith(f"token:lesson-{lesson_id}:")
    assert video_call_gateway.token_count == 1
    forbidden = await client.post(f"/api/v1/lessons/{lesson_id}/video-call")
    assert forbidden.status_code == 403


async def test_cancelling_started_lesson_stops_and_removes_recording(
    client: AsyncClient,
    db: AsyncSession,
    storage,
    video_call_gateway,
) -> None:
    teacher, _, _, course = await prepare_admin_course(client, db)
    start = datetime(2026, 12, 12, 17, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Cancelled recorded lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson_id = lesson_response.json()["id"]

    await logout(client)
    await login(client, teacher.email)
    started = await client.post(f"/api/v1/lessons/{lesson_id}/start")
    assert started.status_code == 200, started.text
    assert video_call_gateway.recording_object_key is not None
    storage.objects[video_call_gateway.recording_object_key] = b"fake mp4"

    cancelled = await client.post(f"/api/v1/lessons/{lesson_id}/cancel")

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert video_call_gateway.recording_object_key not in storage.objects


async def test_completed_livekit_lesson_is_automatically_processed_and_analyzed(
    client: AsyncClient,
    db: AsyncSession,
    storage,
    broker,
    transcriber,
    diarizer,
    analyzer,
    speaker_role_resolver,
    video_call_gateway,
) -> None:
    _, student, subject, course = await prepare_admin_course(client, db)
    topic_response = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={"title": "Квадратные уравнения", "position": 1},
    )
    assert topic_response.status_code == 201, topic_response.text
    topic = topic_response.json()
    start = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Automatically recorded lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
            "topic_ids": [topic["id"]],
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson_id = lesson_response.json()["id"]

    started = await client.post(f"/api/v1/lessons/{lesson_id}/start")
    assert started.status_code == 200, started.text
    assert video_call_gateway.recording_object_key is not None
    video = b"fake-livekit-mp4"
    storage.objects[video_call_gateway.recording_object_key] = video

    completed = await client.post(f"/api/v1/lessons/{lesson_id}/complete")
    assert completed.status_code == 200, completed.text
    listing = await client.get(f"/api/v1/lessons/{lesson_id}/recordings")
    assert listing.status_code == 200, listing.text
    recording = listing.json()[0]
    assert recording["status"] == "queued"
    assert recording["content_type"] == "video/mp4"
    assert broker.job_ids

    pipeline_job = await JobRunner(
        db,
        storage,
        broker,
        transcriber,
        analyzer,
        diarizer=diarizer,
        speaker_role_resolver=speaker_role_resolver,
    ).run(broker.job_ids[-1])
    assert pipeline_job is not None
    assert pipeline_job.status.value == "succeeded"
    assert pipeline_job.result["speakers_resolved"] is True
    assert transcriber.received_audio == video
    assert diarizer.received_audio == video
    assert speaker_role_resolver.context is not None

    listing = await client.get(f"/api/v1/lessons/{lesson_id}/recordings")
    assert listing.json()[0]["status"] == "ready"
    transcript = await client.get(
        f"/api/v1/lessons/{lesson_id}/recordings/{recording['id']}/transcript"
    )
    assert transcript.status_code == 200, transcript.text
    assert {speaker["display_name"] for speaker in transcript.json()["speakers"]} == {
        "Anna Teacher",
        "Mikhail Student",
    }
    analysis = await client.get(
        f"/api/v1/lessons/{lesson_id}/students/{student.id}/analysis"
    )
    assert analysis.status_code == 200, analysis.text
    assert analysis.json()["topic_assessments"][0]["mastery_score"] == 72


async def test_lesson_audio_recording_requires_consent_and_respects_access(
    client: AsyncClient, db: AsyncSession, storage, broker, transcriber, diarizer, analyzer
) -> None:
    teacher, student, subject, course = await prepare_admin_course(client, db)
    topic_response = await client.post(
        f"/api/v1/subjects/{subject['id']}/topics",
        json={"title": "Квадратные уравнения", "position": 1},
    )
    assert topic_response.status_code == 201, topic_response.text
    topic = topic_response.json()
    start = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    lesson_response = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        json={
            "title": "Recorded lesson",
            "scheduled_start_at": start.isoformat(),
            "scheduled_end_at": (start + timedelta(hours=1)).isoformat(),
            "topic_ids": [topic["id"]],
        },
    )
    assert lesson_response.status_code == 201, lesson_response.text
    lesson = lesson_response.json()
    audio = b"ID3-test-audio-payload"

    declined = await client.post(
        f"/api/v1/lessons/{lesson['id']}/recordings",
        data={"consent_confirmed": "false", "duration_seconds": "60"},
        files={"file": ("lesson.mp3", audio, "audio/mpeg")},
    )
    assert declined.status_code == 400, declined.text

    uploaded = await client.post(
        f"/api/v1/lessons/{lesson['id']}/recordings",
        data={"consent_confirmed": "true", "duration_seconds": "60"},
        files={"file": ("lesson.mp3", audio, "audio/mpeg")},
    )
    assert uploaded.status_code == 201, uploaded.text
    recording = uploaded.json()
    assert recording["status"] == "uploaded"
    assert recording["duration_seconds"] == 60
    duplicate = await client.post(
        f"/api/v1/lessons/{lesson['id']}/recordings",
        data={"consent_confirmed": "true"},
        files={"file": ("other.mp3", audio, "audio/mpeg")},
    )
    assert duplicate.status_code == 409, duplicate.text

    queued = await client.post(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}/process"
    )
    assert queued.status_code == 202, queued.text
    job = queued.json()
    assert job["status"] == "queued"
    assert broker.job_ids == [uuid.UUID(job["id"])]
    processed = await JobRunner(db, storage, broker, transcriber).run(uuid.UUID(job["id"]))
    assert processed is not None
    assert processed.status.value == "succeeded"
    job_status = await client.get(f"/api/v1/jobs/{job['id']}")
    assert job_status.status_code == 200, job_status.text
    assert job_status.json()["result"]["segments_count"] == 2
    assert transcriber.received_audio == audio

    queued_diarization = await client.post(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}/diarize"
    )
    assert queued_diarization.status_code == 202, queued_diarization.text
    diarization_job = queued_diarization.json()
    diarized = await JobRunner(
        db, storage, broker, transcriber, diarizer=diarizer
    ).run(uuid.UUID(diarization_job["id"]))
    assert diarized is not None
    assert diarized.status.value == "succeeded"
    assert diarized.result["speaker_count"] == 2
    assert diarizer.received_audio == audio

    teacher_speaker = await client.put(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}"
        f"/transcript/speakers/SPEAKER_00",
        json={"user_id": str(teacher.id)},
    )
    assert teacher_speaker.status_code == 200, teacher_speaker.text
    removed_speaker = await client.delete(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}"
        f"/transcript/speakers/SPEAKER_00"
    )
    assert removed_speaker.status_code == 200, removed_speaker.text
    assert removed_speaker.json()["speakers"][0]["user_id"] is None
    teacher_speaker = await client.put(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}"
        f"/transcript/speakers/SPEAKER_00",
        json={"user_id": str(teacher.id)},
    )
    assert teacher_speaker.status_code == 200, teacher_speaker.text
    student_speaker = await client.put(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}"
        f"/transcript/speakers/SPEAKER_01",
        json={"user_id": str(student.id)},
    )
    assert student_speaker.status_code == 200, student_speaker.text
    assert student_speaker.json()["speaker_revision"] == 5

    queued_analysis = await client.post(
        f"/api/v1/lessons/{lesson['id']}/students/{student.id}/analysis"
    )
    assert queued_analysis.status_code == 202, queued_analysis.text
    analysis_job = queued_analysis.json()
    analyzed = await JobRunner(db, storage, broker, transcriber, analyzer).run(
        uuid.UUID(analysis_job["id"])
    )
    assert analyzed is not None
    assert analyzed.status.value == "succeeded"
    assert analyzer.context is not None
    assert analyzer.context.topics[0].id == uuid.UUID(topic["id"])
    assert analyzer.context.transcript_has_speaker_labels is True
    assert "Anna Teacher:" in analyzer.context.transcript
    assert "Mikhail Student:" in analyzer.context.transcript

    await logout(client)
    await login(client, student.email)
    listing = await client.get(f"/api/v1/lessons/{lesson['id']}/recordings")
    assert listing.status_code == 200, listing.text
    assert [item["id"] for item in listing.json()] == [recording["id"]]
    assert listing.json()[0]["status"] == "ready"
    transcript = await client.get(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}/transcript"
    )
    assert transcript.status_code == 200, transcript.text
    assert transcript.json()["text"] == (
        "Сегодня решаем квадратные уравнения. Сначала найду дискриминант."
    )
    assert transcript.json()["segments"][0]["start"] == 0.0
    assert transcript.json()["segments"][0]["speaker_label"] == "SPEAKER_00"
    assert transcript.json()["segments"][1]["speaker_label"] == "SPEAKER_01"
    assert {speaker["display_name"] for speaker in transcript.json()["speakers"]} == {
        "Anna Teacher",
        "Mikhail Student",
    }
    assert transcript.json()["provider"] == "fake-whisper"
    analysis = await client.get(
        f"/api/v1/lessons/{lesson['id']}/students/{student.id}/analysis"
    )
    assert analysis.status_code == 200, analysis.text
    assert analysis.json()["summary"] == "Ученик тренировался решать квадратные уравнения."
    assert analysis.json()["topic_assessments"][0]["mastery_score"] == 72
    assert analysis.json()["topic_assessments"][0]["confidence"] == 0.5
    assert analysis.json()["topic_assessments"][0]["needs_review"] is True
    assert analysis.json()["transcript_speaker_revision"] == 5
    assert analysis.json()["topic_assessments"][0]["topic_id"] == topic["id"]
    mastery = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/mastery"
    )
    assert mastery.status_code == 200, mastery.text
    profile = mastery.json()
    assert profile["overall_score"] == 72
    assert profile["topics"][0]["mastery_score"] == 72
    assert profile["topics"][0]["lesson_evidence_count"] == 1
    assert profile["topics"][0]["homework_evidence_count"] == 0
    assert profile["topics"][0]["evidence"][0]["source"] == "lesson_analysis"
    downloaded = await client.get(
        f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}/download"
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content == audio
    forbidden = await client.delete(f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}")
    assert forbidden.status_code == 403

    await logout(client)
    await login(client, teacher.email)
    deleted = await client.delete(f"/api/v1/lessons/{lesson['id']}/recordings/{recording['id']}")
    assert deleted.status_code == 204, deleted.text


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
    activated = await client.patch(
        f"/api/v1/courses/{course['id']}", json={"status": "active"}
    )
    assert activated.status_code == 200, activated.text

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
