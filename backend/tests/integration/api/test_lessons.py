"""B2: HTTP coverage for the teacher lesson lifecycle."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.main import app
from app.models import Lesson
from tests.support.fixtures.builders import make_lesson

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.course_fixtures",
    "tests.support.fixtures.lesson_fixtures",
    "tests.support.fixtures.user_fixtures",
)


@pytest.fixture
def client(session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _lesson_payload(name: str, start: str = "2026-01-01", end: str = "2026-01-31"):
    return {"lesson_name": name, "start_date": start, "end_date": end, "problem_ids": []}


def test_lesson_crud_and_reorder_through_http(client, session, course, owner_teacher):
    app.dependency_overrides[get_current_user] = lambda: owner_teacher

    first = client.post(f"/courses/{course.course_id}/lessons", json=_lesson_payload("Buổi 1"))
    second = client.post(f"/courses/{course.course_id}/lessons", json=_lesson_payload("Buổi 2"))
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    route_lessons = session.exec(
        select(Lesson).where(Lesson.course_id == course.course_id).order_by(Lesson.lesson_id)
    ).all()
    assert len(route_lessons) == 2

    lesson_ids = [item.lesson_id for item in route_lessons]
    reordered = client.patch(
        f"/courses/{course.course_id}/lessons/reorder", json={"order": lesson_ids[::-1]}
    )
    assert reordered.status_code == 200, reordered.text
    assert [item["id"] for item in reordered.json()["sessions"]] == lesson_ids[::-1]

    updated = client.patch(
        f"/courses/{course.course_id}/lessons/{lesson_ids[0]}",
        json={"lesson_name": "Buổi đã sửa", "start_date": "2026-02-01", "end_date": "2026-02-28"},
    )
    assert updated.status_code == 200, updated.text
    assert any(item["title"] == "Buổi đã sửa" for item in updated.json()["sessions"])

    duplicated = client.post(
        f"/courses/{course.course_id}/lessons/{lesson_ids[0]}/duplicate",
        json={"new_start_date": "2026-03-01", "new_end_date": "2026-03-31"},
    )
    assert duplicated.status_code == 201, duplicated.text
    assert len(duplicated.json()["sessions"]) == 3

    # Delete one empty lesson; lessons containing problems are protected by the service.
    delete_response = client.delete(f"/courses/{course.course_id}/lessons/{lesson_ids[1]}")
    assert delete_response.status_code == 204, delete_response.text


def test_lesson_mutation_is_owner_only(client, course, other_teacher):
    app.dependency_overrides[get_current_user] = lambda: other_teacher
    response = client.post(
        f"/courses/{course.course_id}/lessons", json=_lesson_payload("Không được phép")
    )
    assert response.status_code == 403, response.text
