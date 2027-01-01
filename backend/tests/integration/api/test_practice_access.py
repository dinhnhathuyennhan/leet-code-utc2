"""Ma trận quyền của khu luyện tập: mỗi endpoint với người chưa đăng nhập, Admin,
Teacher, Student và vai trò lạ.

Service được thay bằng hàm giả luôn raise ``ServiceReached`` (418). Vai trò được phép phải tới
đúng hàm service; vai trò còn lại phải bị chặn trước đó.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from types import ModuleType, SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.dependencies import Role, get_current_user
from app.core.exceptions import AppError
from app.core.utils.datetime_utils import VN_TZ
from app.main import app
from app.models import User
from app.modules.practice import (
    admin_service,
    daily_service,
    roadmap_service,
    submission_service,
)
from tests.support.fixtures.builders import make_user

pytest_plugins = ("tests.support.fixtures.api_fixtures",)

CODE = {"language": "python", "code": "print(1)"}
STAGE = {"title_vi": "Mảng", "title_en": "Array"}


class ServiceReached(AppError):
    status_code = 418
    error_code = "SERVICE_REACHED"


@dataclass(frozen=True)
class Endpoint:
    method: str
    path: str
    role: int
    service: ModuleType
    function: str
    body: dict | None = None

    def __str__(self) -> str:
        return f"{self.method} {self.path}"


ENDPOINTS = [
    Endpoint("GET", "/practice/today", Role.STUDENT, daily_service, "get_today"),
    Endpoint("GET", "/practice/roadmap", Role.STUDENT, roadmap_service, "get_roadmap"),
    Endpoint("GET", "/practice/stages/1", Role.STUDENT, roadmap_service, "get_stage"),
    Endpoint("GET", "/practice/problems/1", Role.STUDENT, submission_service, "get_problem"),
    Endpoint("POST", "/practice/problems/1/run", Role.STUDENT, submission_service, "run", CODE),
    Endpoint("POST", "/practice/problems/1/submissions", Role.STUDENT, submission_service, "submit", CODE),
    Endpoint("GET", "/practice/submissions", Role.STUDENT, submission_service, "list_submissions"),
    Endpoint("GET", "/practice/submissions/1", Role.STUDENT, submission_service, "get_submission"),
    Endpoint("POST", "/practice/submissions/1/regrade", Role.STUDENT, submission_service, "regrade"),
    Endpoint("GET", "/admin/roadmap/stages", Role.ADMIN, admin_service, "list_stages"),
    Endpoint("POST", "/admin/roadmap/stages", Role.ADMIN, admin_service, "create_stage", STAGE),
    Endpoint("PATCH", "/admin/roadmap/stages/reorder", Role.ADMIN, admin_service, "reorder_stages", {"order": [2, 1]}),
    Endpoint("PATCH", "/admin/roadmap/stages/1", Role.ADMIN, admin_service, "update_stage", {"title_vi": "Mới"}),
    Endpoint("DELETE", "/admin/roadmap/stages/1", Role.ADMIN, admin_service, "delete_stage"),
    Endpoint("PUT", "/admin/roadmap/stages/1/items", Role.ADMIN, admin_service, "replace_items", {"items": []}),
    Endpoint("POST", "/admin/roadmap/stages/1/publish", Role.ADMIN, admin_service, "publish_stage"),
    Endpoint("POST", "/admin/roadmap/stages/1/unpublish", Role.ADMIN, admin_service, "unpublish_stage"),
    Endpoint("GET", "/admin/roadmap/health", Role.ADMIN, admin_service, "get_health"),
    Endpoint("POST", "/admin/practice/problems/1/rejudge", Role.ADMIN, submission_service, "rejudge_failed"),
]
UNKNOWN_ROLE = 99


def _login(session, role_id: int) -> User:
    user = make_user(session, f"user{role_id}", role_id)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return user


def _call(client: TestClient, endpoint: Endpoint):
    return client.request(endpoint.method, endpoint.path, json=endpoint.body)


@pytest.fixture()
def reached(monkeypatch) -> list[str]:
    """Thay mọi hàm service bằng hàm giả; trả về danh sách hàm đã được gọi."""
    calls: list[str] = []

    def fake(name: str):
        def function(*args, **kwargs):
            calls.append(name)
            raise ServiceReached(name)

        return function

    for endpoint in ENDPOINTS:
        monkeypatch.setattr(endpoint.service, endpoint.function, fake(endpoint.function))
    return calls


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=str)
def test_requires_login(client, reached, endpoint):
    assert _call(client, endpoint).status_code == 401
    assert reached == []


@pytest.mark.parametrize("role_id", [Role.ADMIN, Role.TEACHER, Role.STUDENT, UNKNOWN_ROLE])
@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=str)
def test_only_allowed_role_reaches_service(client, session, reached, endpoint, role_id):
    _login(session, role_id)

    response = _call(client, endpoint)

    if role_id == endpoint.role:
        assert response.status_code == 418, response.text
        assert reached == [endpoint.function]
    else:
        assert response.status_code == 403
        assert reached == []


def test_matrix_covers_every_practice_route():
    declared = {
        (method.upper(), re.sub(r"\{\w+\}", "1", path))  # ma trận dùng id 1 cho mọi tham số
        for path, operations in app.openapi()["paths"].items()
        if path.startswith(("/practice", "/admin/roadmap", "/admin/practice"))
        for method in operations
    }

    assert {(endpoint.method, endpoint.path) for endpoint in ENDPOINTS} == declared


# ---------- Mã trạng thái và tham số truyền xuống service ----------


@pytest.mark.parametrize(("path", "function", "body"), [
    ("/practice/problems/3/submissions", "submit", CODE),
    ("/practice/submissions/7/regrade", "regrade", None),
])
def test_submit_and_regrade_return_202(client, session, monkeypatch, path, function, body):
    _login(session, Role.STUDENT)
    monkeypatch.setattr(
        submission_service, function,
        lambda *args, **kwargs: SimpleNamespace(submission_id=7, status="pending"),
    )

    response = client.post(path, json=body)

    assert response.status_code == 202
    assert response.json() == {"submission_id": 7, "status": "pending"}


def test_list_submissions_passes_filters_and_paging(client, session, monkeypatch):
    user = _login(session, Role.STUDENT)
    received = {}

    def fake(_session, current_user, **kwargs):
        received.update(kwargs, user=current_user)
        item = {
            "id": 1, "problem_id": 3, "problem_title": "Two Sum", "language": "python",
            "status": "accepted", "passed_count": 10, "total_testcases": 10,
            "submitted_datetime": datetime(2026, 1, 10, tzinfo=VN_TZ),
        }
        return {"items": [item], "total": 1, "page": 2, "page_size": 5}

    monkeypatch.setattr(submission_service, "list_submissions", fake)

    response = client.get(
        "/practice/submissions", params={"problem_id": 3, "page": 2, "page_size": 5}
    )

    assert response.status_code == 200, response.text
    assert received == {"problem_id": 3, "page": 2, "page_size": 5, "user": user}


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
def test_list_submissions_rejects_invalid_paging(client, session, reached, params):
    _login(session, Role.STUDENT)

    assert client.get("/practice/submissions", params=params).status_code == 422
    assert reached == []


def test_create_stage_returns_201_and_delete_returns_204(client, session, monkeypatch):
    _login(session, Role.ADMIN)
    stage = {
        "stage_id": 1, "position": 1, **STAGE, "summary_vi": "", "summary_en": "",
        "reading_vi": "", "reading_en": "", "status": "draft", "items": [],
        "publish_issues": [{"code": "MISSING_PRACTICE", "current": 0, "required": 3}],
    }
    monkeypatch.setattr(admin_service, "create_stage", lambda *args: stage)
    monkeypatch.setattr(admin_service, "delete_stage", lambda *args: None)

    created = client.post("/admin/roadmap/stages", json=STAGE)
    deleted = client.delete("/admin/roadmap/stages/1")

    assert created.status_code == 201
    assert created.json()["publish_issues"] == [
        {"code": "MISSING_PRACTICE", "current": 0, "required": 3, "problem_id": None}
    ]
    assert (deleted.status_code, deleted.content) == (204, b"")


@pytest.mark.parametrize(("method", "path", "body"), [
    ("POST", "/admin/roadmap/stages", {"title_vi": " ", "title_en": "Array"}),
    ("PATCH", "/admin/roadmap/stages/1", {"title_vi": None}),
    ("PUT", "/admin/roadmap/stages/1/items", {"items": [
        {"problem_id": 1, "section": "practice"}, {"problem_id": 1, "section": "apply"},
    ]}),
])
def test_invalid_stage_body_returns_422(client, session, reached, method, path, body):
    _login(session, Role.ADMIN)

    response = client.request(method, path, json=body)

    assert response.status_code == 422
    assert set(response.json()) == {"error_code", "message"}
    assert reached == []
