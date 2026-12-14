import uuid
from unittest.mock import AsyncMock

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import CourseEnrollment
from app.models.boards import Board
from app.models.user import UserRole
from app.realtime.boards import BoardParticipant, BoardRealtimeHub
from app.services.boards import BoardService
from tests.factories import create_user
from tests.test_assignments import login, logout, prepare_course


async def test_board_presence_counts_unique_users() -> None:
    hub = BoardRealtimeHub()
    board_id = uuid.uuid4()
    student_id = str(uuid.uuid4())
    teacher_id = str(uuid.uuid4())
    first_student_socket = AsyncMock()
    second_student_socket = AsyncMock()
    teacher_socket = AsyncMock()

    await hub.connect(
        board_id,
        first_student_socket,
        BoardParticipant("student-tab-1", student_id, "Михаил Соколов", "student"),
    )
    await hub.connect(
        board_id,
        second_student_socket,
        BoardParticipant("student-tab-2", student_id, "Михаил Соколов", "student"),
    )
    await hub.connect(
        board_id,
        teacher_socket,
        BoardParticipant("teacher-tab", teacher_id, "Анна Смирнова", "teacher"),
    )

    participants = await hub.participants(board_id)
    assert {participant["user_id"] for participant in participants} == {
        student_id,
        teacher_id,
    }
    assert len(participants) == 2

    await hub.disconnect(board_id, "student-tab-1")
    assert len(await hub.participants(board_id)) == 2


async def test_student_can_manage_personal_board_without_course(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher, student, _topic, _course = await prepare_course(client, db)
    await logout(client)
    await login(client, student.email)

    created = await client.post(
        "/api/v1/boards/personal",
        json={
            "title": "Мои заметки",
            "initial_state": {"type": "excalidraw", "elements": []},
        },
    )
    assert created.status_code == 201, created.text
    board = created.json()
    assert board["scope"] == "personal"
    assert board["course_id"] is None
    assert board["student_id"] == str(student.id)

    listed = await client.get(
        "/api/v1/boards", params={"include_archived": True}
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [board["id"]]

    archived = await client.delete(f"/api/v1/boards/{board['id']}")
    assert archived.status_code == 204, archived.text
    restored = await client.post(f"/api/v1/boards/{board['id']}/restore")
    assert restored.status_code == 200, restored.text

    await logout(client)
    await login(client, teacher.email)
    forbidden = await client.get(f"/api/v1/boards/{board['id']}")
    assert forbidden.status_code == 403, forbidden.text


async def test_shared_board_is_available_to_each_selected_student(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher, first_student, _topic, course = await prepare_course(client, db)
    second_student = await create_user(
        db,
        email="second-student@example.com",
        role=UserRole.STUDENT,
        full_name="Second Student",
    )
    db.add(
        CourseEnrollment(
            course_id=uuid.UUID(str(course["id"])),
            student_id=second_student.id,
            created_by_id=teacher.id,
        )
    )
    await db.commit()

    created = await client.post(
        "/api/v1/boards",
        json={
            "course_id": course["id"],
            "student_ids": [str(first_student.id), str(second_student.id)],
            "title": "Shared formulas",
            "initial_state": {"type": "excalidraw", "elements": []},
        },
    )
    assert created.status_code == 201, created.text
    board = created.json()
    assert board["student_ids"] == [str(first_student.id), str(second_student.id)]

    for student in (first_student, second_student):
        listed = await client.get(
            "/api/v1/boards",
            params={"course_id": course["id"], "student_id": str(student.id)},
        )
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()] == [board["id"]]

        await logout(client)
        await login(client, student.email)
        details = await client.get(f"/api/v1/boards/{board['id']}")
        assert details.status_code == 200, details.text
        await logout(client)
        await login(client, teacher.email)


async def test_teacher_can_delete_board_permanently(
    client: AsyncClient, db: AsyncSession
) -> None:
    _teacher, student, _topic, course = await prepare_course(client, db)
    created = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        json={"title": "Temporary board", "initial_state": {"elements": []}},
    )
    assert created.status_code == 201, created.text
    board_id = created.json()["id"]

    deleted = await client.delete(f"/api/v1/boards/{board_id}/permanent")
    assert deleted.status_code == 204, deleted.text
    missing = await client.get(f"/api/v1/boards/{board_id}")
    assert missing.status_code == 404, missing.text


async def test_board_lifecycle_and_access(client: AsyncClient, db: AsyncSession) -> None:
    teacher, student, _topic, course = await prepare_course(client, db)
    original_state = {
        "elements": [],
        "appState": {"zoom": 1},
    }
    created = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        json={"title": "Quadratic equations", "initial_state": original_state},
    )
    assert created.status_code == 201, created.text
    board = created.json()
    board_id = board["id"]
    assert board["state_version"] == 1
    assert board["state"] == original_state

    listed = await client.get(f"/api/v1/courses/{course['id']}/students/{student.id}/boards")
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [board_id]
    assert "state" not in listed.json()[0]

    listed_by_student = await client.get("/api/v1/boards", params={"student_id": str(student.id)})
    assert listed_by_student.status_code == 200, listed_by_student.text
    assert [item["id"] for item in listed_by_student.json()] == [board_id]

    listed_by_course = await client.get("/api/v1/boards", params={"course_id": course["id"]})
    assert listed_by_course.status_code == 200, listed_by_course.text
    assert [item["id"] for item in listed_by_course.json()] == [board_id]

    await logout(client)
    await login(client, student.email)
    details = await client.get(f"/api/v1/boards/{board_id}")
    assert details.status_code == 200, details.text
    assert details.json()["state"] == original_state

    changed_state = {
        "elements": [{"id": "formula-1", "type": "text", "text": "D=b²-4ac"}],
        "appState": {"zoom": 1.25},
    }
    saved = await client.put(
        f"/api/v1/boards/{board_id}/state",
        json={"expected_version": 1, "state": changed_state},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["state_version"] == 2
    assert saved.json()["state"] == changed_state

    stale = await client.put(
        f"/api/v1/boards/{board_id}/state",
        json={"expected_version": 1, "state": {"elements": []}},
    )
    assert stale.status_code == 409, stale.text

    revisions = await client.get(f"/api/v1/boards/{board_id}/revisions")
    assert revisions.status_code == 200, revisions.text
    assert [item["version"] for item in revisions.json()] == [2, 1]
    assert {item["saved_by_name"] for item in revisions.json()} == {
        teacher.full_name,
        student.full_name,
    }
    original_revision_id = revisions.json()[1]["id"]

    await logout(client)
    await login(client, teacher.email)
    restored = await client.post(
        f"/api/v1/boards/{board_id}/revisions/{original_revision_id}/restore",
        json={"expected_version": 2},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["state_version"] == 3
    assert restored.json()["state"] == original_state

    renamed = await client.patch(f"/api/v1/boards/{board_id}", json={"title": "Discriminant"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Discriminant"

    archived = await client.delete(f"/api/v1/boards/{board_id}")
    assert archived.status_code == 204, archived.text
    active_only = await client.get(f"/api/v1/courses/{course['id']}/students/{student.id}/boards")
    assert active_only.status_code == 200, active_only.text
    assert active_only.json() == []
    with_archived = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        params={"include_archived": True},
    )
    assert with_archived.status_code == 200, with_archived.text
    assert with_archived.json()[0]["status"] == "archived"

    restored_board = await client.post(f"/api/v1/boards/{board_id}/restore")
    assert restored_board.status_code == 200, restored_board.text
    assert restored_board.json()["status"] == "active"

    archived_again = await client.delete(f"/api/v1/boards/{board_id}")
    assert archived_again.status_code == 204, archived_again.text

    cannot_change = await client.put(
        f"/api/v1/boards/{board_id}/state",
        json={"expected_version": 3, "state": changed_state},
    )
    assert cannot_change.status_code == 409, cannot_change.text

    await logout(client)
    outsider = await create_user(
        db,
        email="outsider@example.com",
        role=UserRole.STUDENT,
        full_name="Outside Student",
    )
    await login(client, outsider.email)
    forbidden = await client.get(f"/api/v1/boards/{board_id}")
    assert forbidden.status_code == 403, forbidden.text


async def test_realtime_board_updates_merge_excalidraw_elements(
    client: AsyncClient, db: AsyncSession
) -> None:
    teacher, student, _topic, course = await prepare_course(client, db)
    initial_state = {
        "type": "excalidraw",
        "version": 2,
        "elements": [{"id": "teacher-note", "type": "text", "version": 1, "text": "D = b² − 4ac"}],
        "appState": {"viewBackgroundColor": "#ffffff"},
        "files": {},
    }
    created = await client.post(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        json={"title": "Shared board", "initial_state": initial_state},
    )
    assert created.status_code == 201, created.text

    updated = await BoardService(db).save_realtime_state(
        uuid.UUID(created.json()["id"]),
        {
            "type": "excalidraw",
            "version": 2,
            "elements": [
                {
                    "id": "student-answer",
                    "type": "text",
                    "version": 1,
                    "text": "D = 9",
                }
            ],
            "appState": {"viewBackgroundColor": "#f8f9fa"},
            "files": {},
        },
        teacher,
    )

    assert updated.state_version == 2
    assert [element["id"] for element in updated.state["elements"]] == [
        "student-answer",
        "teacher-note",
    ]
    assert updated.state["appState"]["viewBackgroundColor"] == "#f8f9fa"

    board_model = await db.get(Board, updated.id)
    assert board_model is not None
    board_model.state = {
        **board_model.state,
        "elements": [
            *board_model.state["elements"],
            {"id": "legacy-note", "type": "sticky", "text": "Old note"},
        ],
    }
    await db.commit()

    newer = await BoardService(db).save_realtime_state(
        updated.id,
        {
            "type": "excalidraw",
            "version": 2,
            "elements": [
                {
                    "id": "teacher-note",
                    "type": "text",
                    "version": 2,
                    "text": "D = b² − 4ac = 9",
                }
            ],
            "appState": {},
            "files": {},
        },
        teacher,
    )
    note = next(element for element in newer.state["elements"] if element["id"] == "teacher-note")
    assert note["text"] == "D = b² − 4ac = 9"
    assert all(element["id"] != "legacy-note" for element in newer.state["elements"])
