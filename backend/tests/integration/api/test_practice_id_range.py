"""Id vượt cột ``INTEGER`` của PostgreSQL phải trả 422, không để database báo lỗi thành 500.

SQLite nhận số 64 bit nên không tự lộ lỗi này; test kiểm tra id bị chặn trước khi tới service.
"""

import pytest

from app.core.dependencies import Role, get_current_user
from app.main import app
from tests.support.fixtures.builders import make_stage, make_user

pytest_plugins = ("tests.support.fixtures.api_fixtures",)

MAX_ID = 2147483647
MIN_ID = -2147483648
CODE = {"language": "python", "code": "print(1)"}

PATH_ROUTES = [
    (Role.STUDENT, "GET", "/practice/stages/{id}", None),
    (Role.STUDENT, "GET", "/practice/problems/{id}", None),
    (Role.STUDENT, "POST", "/practice/problems/{id}/run", CODE),
    (Role.STUDENT, "POST", "/practice/problems/{id}/submissions", CODE),
    (Role.STUDENT, "GET", "/practice/submissions/{id}", None),
    (Role.STUDENT, "POST", "/practice/submissions/{id}/regrade", None),
    (Role.STUDENT, "GET", "/practice/submissions?problem_id={id}", None),
    (Role.ADMIN, "PATCH", "/admin/roadmap/stages/{id}", {"title_vi": "Mới"}),
    (Role.ADMIN, "DELETE", "/admin/roadmap/stages/{id}", None),
    (Role.ADMIN, "PUT", "/admin/roadmap/stages/{id}/items", {"items": []}),
    (Role.ADMIN, "POST", "/admin/roadmap/stages/{id}/publish", None),
    (Role.ADMIN, "POST", "/admin/roadmap/stages/{id}/unpublish", None),
    (Role.ADMIN, "POST", "/admin/practice/problems/{id}/rejudge", None),
]


@pytest.fixture
def call(client, session):
    def _call(role, method, url, body=None):
        user = make_user(session, f"user{role}", role)
        session.commit()
        app.dependency_overrides[get_current_user] = lambda: user
        return client.request(method, url, json=body)

    return _call


def _assert_rejected(response) -> None:
    assert response.status_code == 422, response.text
    assert response.json()["error_code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("value", [MAX_ID + 1, 99999999999, 10**30, MIN_ID - 1, -99999999999])
@pytest.mark.parametrize(("role", "method", "url", "body"), PATH_ROUTES)
def test_id_out_of_range_is_422(call, role, method, url, body, value):
    _assert_rejected(call(role, method, url.format(id=value), body))


@pytest.mark.parametrize("value", [MAX_ID, 0, -1, MIN_ID])
@pytest.mark.parametrize(("role", "method", "url", "body"), PATH_ROUTES)
def test_id_in_range_is_still_404(call, role, method, url, body, value):
    assert call(role, method, url.format(id=value), body).status_code == 404


def test_every_route_with_an_id_is_covered():
    declared = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith(("/practice", "/admin/roadmap", "/admin/practice")) and "{" in path
        for method in operations
    }
    covered = {
        (method, url.replace("{id}", name))
        for _, method, url, _ in PATH_ROUTES if "?" not in url
        for name in ("{stage_id}", "{problem_id}", "{submission_id}")
    }
    assert declared <= covered


def test_too_large_page_is_422(call):
    _assert_rejected(call(Role.STUDENT, "GET", f"/practice/submissions?page={10**18}"))


@pytest.mark.parametrize("value", [MAX_ID + 1, MIN_ID - 1])
def test_id_out_of_range_in_stage_items_is_422(call, session, value):
    stage_id = make_stage(session, 1, status="draft").stage_id
    session.commit()
    body = {"items": [{"problem_id": value, "section": "practice"}]}

    _assert_rejected(call(Role.ADMIN, "PUT", f"/admin/roadmap/stages/{stage_id}/items", body))


def test_too_large_id_in_stage_order_is_422(call):
    _assert_rejected(
        call(Role.ADMIN, "PATCH", "/admin/roadmap/stages/reorder", {"order": [MAX_ID + 1]})
    )
