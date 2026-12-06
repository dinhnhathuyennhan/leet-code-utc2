"""Integration tests for POST /problems/import and POST /problems/import/preview.

Tests the HTTP layer end-to-end using the real FastAPI app backed by an
in-memory SQLite database (via the `session` fixture from conftest.py).
Auth is bypassed by overriding `get_current_user` with a fixed User object.
"""
import json
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session
from app.core.dependencies import Role, get_current_user
from app.main import app
from app.models import User
from app.modules.problems.importer import MAX_PROBLEM_IMPORT_BYTES, MAX_PROBLEMS_PER_IMPORT

pytest_plugins = (
    "tests.support.fixtures.problem_fixtures",
    "tests.support.fixtures.api_fixtures",
)

JSON_MIME = "application/json"

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(session) -> Iterator[TestClient]:
    """TestClient wired to the current test's in-memory session."""
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login_as(role_id: int) -> None:
    """Override get_current_user so no JWT is needed."""
    user = User(
        user_id=uuid.uuid4(),
        full_name="Test User",
        email=f"user_{role_id}_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password="placeholder",
        role_id=role_id,
    )
    app.dependency_overrides[get_current_user] = lambda: user


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _valid_problem_payload(**overrides) -> dict:
    """Return a minimal valid problem dict (10 testcases: 3 sample + 7 hidden).

    ``function_name`` là tiện ích của helper: đặt tên hàm trong ``signature``.
    """
    function_name = overrides.pop("function_name", "sumTwoNumbers")
    base = {
        "title": "Sum Two Numbers",
        "report": None,
        "signature": {
            "function_name": function_name,
            "params": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
            "return_type": "int",
        },
        "description": "Return the sum of two numbers.",
        "constraints": "-1000 <= a, b <= 1000",
        "level": "easy",
        "time_limit_seconds": 2,
        "start_datetime": "2026-01-01T00:00:00+07:00",
        "end_datetime": "2099-12-31T23:59:00+07:00",
        "testcases": [
            {"input": [i, i + 1], "expected_output": 2 * i + 1, "is_sample": i < 3}
            for i in range(10)
        ],
    }
    base.update(overrides)
    return base


def _upload(client: TestClient, endpoint: str, problems: list, filename: str = "problems.json"):
    """POST a JSON file containing the given problems list to `endpoint`."""
    raw = json.dumps({"problems": problems}).encode()
    return client.post(endpoint, files={"file": (filename, raw, JSON_MIME)})


# ---------------------------------------------------------------------------
# Auth tests — preview
# ---------------------------------------------------------------------------


def test_preview_requires_auth(client):
    raw = json.dumps({"problems": [_valid_problem_payload()]}).encode()
    response = client.post("/problems/import/preview", files={"file": ("p.json", raw, JSON_MIME)})
    assert response.status_code in (401, 403)


def test_preview_allowed_for_admin(client):
    _login_as(Role.ADMIN)
    response = _upload(client, "/problems/import/preview", [_valid_problem_payload()])
    assert response.status_code == 200


# Ngân hàng bài chỉ Admin được thêm: Teacher cũng bị chặn như Student
@pytest.mark.parametrize("role_id", [Role.TEACHER, Role.STUDENT])
def test_preview_forbidden_for_teacher_and_student(client, role_id):
    _login_as(role_id)
    response = _upload(client, "/problems/import/preview", [_valid_problem_payload()])
    assert response.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Auth tests — import
# ---------------------------------------------------------------------------


def test_import_requires_auth(client):
    raw = json.dumps({"problems": [_valid_problem_payload()]}).encode()
    response = client.post("/problems/import", files={"file": ("p.json", raw, JSON_MIME)})
    assert response.status_code in (401, 403)


def test_import_allowed_for_admin(client):
    _login_as(Role.ADMIN)
    response = _upload(client, "/problems/import", [_valid_problem_payload()])
    assert response.status_code == 201


@pytest.mark.parametrize("role_id", [Role.TEACHER, Role.STUDENT])
def test_import_forbidden_for_teacher_and_student(client, role_id):
    _login_as(role_id)
    response = _upload(client, "/problems/import", [_valid_problem_payload()])
    assert response.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Preview — valid file
# ---------------------------------------------------------------------------


def test_preview_valid_file_returns_200_and_valid_true(client):
    _login_as(Role.ADMIN)
    response = _upload(client, "/problems/import/preview", [_valid_problem_payload()])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["problem_count"] == 1
    assert data["ready_problem_count"] == 1
    assert data["testcase_count"] == 10
    assert data["sample_testcase_count"] == 3
    assert data["hidden_testcase_count"] == 7
    assert data["issues"] == []


def test_preview_two_unique_problems_returns_correct_counts(client):
    _login_as(Role.ADMIN)
    problems = [
        _valid_problem_payload(title="Alpha Problem", description="Alpha unique description."),
        _valid_problem_payload(title="Beta Problem", description="Beta unique description entirely different."),
    ]
    response = _upload(client, "/problems/import/preview", problems)
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["problem_count"] == 2
    assert data["ready_problem_count"] == 2
    assert data["testcase_count"] == 20
    assert data["sample_testcase_count"] == 6
    assert data["hidden_testcase_count"] == 14
    assert data["issues"] == []


# ---------------------------------------------------------------------------
# Preview — validation failures
# ---------------------------------------------------------------------------


def test_preview_non_json_extension_returns_valid_false(client):
    _login_as(Role.ADMIN)
    raw = b'{"problems": []}'
    response = client.post("/problems/import/preview", files={"file": ("p.csv", raw, JSON_MIME)})
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert len(data["issues"]) >= 1


def test_preview_oversized_file_returns_valid_false(client):
    _login_as(Role.ADMIN)
    raw = b"x" * (MAX_PROBLEM_IMPORT_BYTES + 1)
    response = client.post("/problems/import/preview", files={"file": ("big.json", raw, JSON_MIME)})
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert len(data["issues"]) >= 1
    assert "25" in data["issues"][0]["message"]


def test_preview_too_many_problems_returns_valid_false(client):
    _login_as(Role.ADMIN)
    # Build minimal stubs exceeding the limit — no need for valid payloads
    items = [{"title": f"P{i}"} for i in range(MAX_PROBLEMS_PER_IMPORT + 1)]
    raw = json.dumps({"problems": items}).encode()
    response = client.post("/problems/import/preview", files={"file": ("too_many.json", raw, JSON_MIME)})
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False


def test_preview_problem_with_too_few_testcases_returns_valid_false(client):
    _login_as(Role.ADMIN)
    p = _valid_problem_payload()
    p["testcases"] = p["testcases"][:5]  # only 5 — below minimum 10
    response = _upload(client, "/problems/import/preview", [p])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False


def test_preview_problem_with_no_sample_testcases_returns_valid_false(client):
    _login_as(Role.ADMIN)
    p = _valid_problem_payload()
    for tc in p["testcases"]:
        tc["is_sample"] = False  # all hidden, 0 sample
    response = _upload(client, "/problems/import/preview", [p])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False


# ---------------------------------------------------------------------------
# Preview — duplicate detection
# ---------------------------------------------------------------------------


def test_preview_duplicate_in_file_returns_valid_false(client):
    _login_as(Role.ADMIN)
    p1 = _valid_problem_payload(title="Dup Problem", description="Duplicate statement.")
    p2 = _valid_problem_payload(title="DUP PROBLEM", description="Duplicate statement.")
    response = _upload(client, "/problems/import/preview", [p1, p2])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert any("trùng" in issue["message"] for issue in data["issues"])


def test_preview_duplicate_with_db_problem_returns_valid_false(client, problem_factory):
    _login_as(Role.ADMIN)
    # problem_factory() creates a "Two Sum" problem with function_name=two_sum,
    # description="Return matching indexes.", constraints="1 <= n <= 100" (from builders.py)
    existing = problem_factory()
    p = _valid_problem_payload(
        title="Two Sum",
        description="Return matching indexes.",
        function_name="two_sum",
        constraints="1 <= n <= 100",
    )
    response = _upload(client, "/problems/import/preview", [p])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert any("trùng" in issue["message"] for issue in data["issues"])
    # The existing problem's ID must appear in the issue message
    assert any(str(existing.problem_id) in issue["message"] for issue in data["issues"])


def test_preview_duplicate_message_includes_existing_problem_title(client, problem_factory):
    _login_as(Role.ADMIN)
    existing = problem_factory(title="Two Sum")
    p = _valid_problem_payload(
        title="Two Sum",
        description="Return matching indexes.",
        function_name="two_sum",
        constraints="1 <= n <= 100",
    )
    response = _upload(client, "/problems/import/preview", [p])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert any("Two Sum" in issue["message"] for issue in data["issues"])
    assert any(f"ID {existing.problem_id}" in issue["message"] for issue in data["issues"])


# ---------------------------------------------------------------------------
# Import — valid file
# ---------------------------------------------------------------------------


def test_import_valid_file_returns_201(client):
    _login_as(Role.ADMIN)
    p = _valid_problem_payload(title="Unique Import Problem", description="Unique statement for import.")
    response = _upload(client, "/problems/import", [p])
    assert response.status_code == 201
    data = response.json()
    assert data["created_count"] == 1
    assert len(data["problems"]) == 1
    assert data["problems"][0]["title"] == "Unique Import Problem"
    assert data["problems"][0]["total_number_testcase"] == 10


def test_import_two_unique_problems_at_once(client):
    _login_as(Role.ADMIN)
    problems = [
        _valid_problem_payload(title="Alpha Import", description="Alpha unique import statement."),
        _valid_problem_payload(title="Beta Import", description="Beta unique import statement entirely different."),
    ]
    response = _upload(client, "/problems/import", problems)
    assert response.status_code == 201
    data = response.json()
    assert data["created_count"] == 2
    titles = [p["title"] for p in data["problems"]]
    assert "Alpha Import" in titles
    assert "Beta Import" in titles


# ---------------------------------------------------------------------------
# Import — validation / duplicate failures
# ---------------------------------------------------------------------------


def test_import_non_json_file_extension_returns_error(client):
    _login_as(Role.ADMIN)
    raw = b'{"problems": []}'
    response = client.post("/problems/import", files={"file": ("p.csv", raw, JSON_MIME)})
    assert response.status_code in (400, 422)


def test_import_duplicate_in_db_returns_error(client, problem_factory):
    _login_as(Role.ADMIN)
    # Existing bank problem: title="Two Sum", fn=two_sum, desc="Return matching indexes.", constraints="1 <= n <= 100"
    problem_factory()
    p = _valid_problem_payload(
        title="Two Sum",
        description="Return matching indexes.",
        function_name="two_sum",
        constraints="1 <= n <= 100",
    )
    response = _upload(client, "/problems/import", [p])
    assert response.status_code in (400, 422)
    body = response.json()
    assert "trùng" in str(body).lower()


def test_import_duplicate_message_includes_existing_problem_title(client, problem_factory):
    _login_as(Role.ADMIN)
    problem_factory(title="Two Sum")
    p = _valid_problem_payload(
        title="Two Sum",
        description="Return matching indexes.",
        function_name="two_sum",
        constraints="1 <= n <= 100",
    )
    response = _upload(client, "/problems/import", [p])
    assert response.status_code in (400, 422)
    body_text = str(response.json())
    assert "Two Sum" in body_text


def test_import_duplicate_within_file_returns_error(client):
    _login_as(Role.ADMIN)
    p1 = _valid_problem_payload(title="Dup Problem", description="Duplicate statement.")
    p2 = _valid_problem_payload(title="DUP PROBLEM", description="Duplicate statement.")
    response = _upload(client, "/problems/import", [p1, p2])
    assert response.status_code in (400, 422)
    body_text = str(response.json())
    assert "trùng" in body_text.lower()


def test_import_missing_file_field_returns_422(client):
    _login_as(Role.ADMIN)
    response = client.post("/problems/import")
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Format mới: signature + tags
# ---------------------------------------------------------------------------


def test_preview_rejects_legacy_format_without_signature(client):
    _login_as(Role.ADMIN)
    legacy = _valid_problem_payload()
    legacy.pop("signature")
    legacy["function_name"] = "sumTwoNumbers"
    legacy["starter_codes"] = {"python": "class Solution:\n    def sumTwoNumbers(self, a, b): pass"}
    response = _upload(client, "/problems/import/preview", [legacy])
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert "function_name, starter_codes" in data["issues"][0]["message"]
    assert "signature" in data["issues"][0]["message"]


def test_preview_reports_testcase_type_mismatch_with_position(client):
    _login_as(Role.ADMIN)
    problem = _valid_problem_payload()
    problem["testcases"][3] = {"input": [3, "4"], "expected_output": 7, "is_sample": False}
    data = _upload(client, "/problems/import/preview", [problem]).json()
    assert data["valid"] is False
    assert "Testcase #4, tham số b: cần int" in data["issues"][0]["message"]


def test_preview_reports_unknown_tag(client):
    _login_as(Role.ADMIN)
    response = _upload(
        client, "/problems/import/preview", [_valid_problem_payload(tags=["array", "no-such-tag"])]
    )
    data = response.json()
    assert data["valid"] is False
    assert data["issues"] == [{
        "index": 1, "code": None, "message": "Problem #1: tag không tồn tại: no-such-tag",
    }]


def test_import_unknown_tag_returns_422_and_writes_nothing(client, session):
    from sqlmodel import select

    from app.models import Problem

    _login_as(Role.ADMIN)
    response = _upload(client, "/problems/import", [
        _valid_problem_payload(title="A", description="first"),
        _valid_problem_payload(title="B", description="second", tags=["no-such-tag"]),
    ])
    assert response.status_code == 422
    assert "Problem #2: tag không tồn tại: no-such-tag" in response.json()["message"]
    assert session.exec(select(Problem)).all() == []


def test_import_saves_signature_and_tags(client):
    _login_as(Role.ADMIN)
    payload = _valid_problem_payload(tags=["math", "array"])
    response = _upload(client, "/problems/import", [payload])
    assert response.status_code == 201, response.text
    problem_id = response.json()["problems"][0]["id"]

    detail = client.get(f"/problems/{problem_id}").json()
    assert detail["signature"] == payload["signature"]
    assert detail["function_name"] == "sumTwoNumbers"
    # Tag trả theo sort_order của danh sách tag, không theo thứ tự gửi lên
    assert [tag["slug"] for tag in detail["tags"]] == ["array", "math"]
    assert detail["testcases"][0]["input"] == [0, 1]
