from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from tests.factories import create_user
from tests.test_assignments import login, logout, prepare_course


async def test_board_lifecycle_and_access(
    client: AsyncClient, db: AsyncSession
) -> None:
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

    listed = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards"
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [board_id]
    assert "state" not in listed.json()[0]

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

    renamed = await client.patch(
        f"/api/v1/boards/{board_id}", json={"title": "Discriminant"}
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Discriminant"

    archived = await client.delete(f"/api/v1/boards/{board_id}")
    assert archived.status_code == 204, archived.text
    active_only = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards"
    )
    assert active_only.status_code == 200, active_only.text
    assert active_only.json() == []
    with_archived = await client.get(
        f"/api/v1/courses/{course['id']}/students/{student.id}/boards",
        params={"include_archived": True},
    )
    assert with_archived.status_code == 200, with_archived.text
    assert with_archived.json()[0]["status"] == "archived"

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
