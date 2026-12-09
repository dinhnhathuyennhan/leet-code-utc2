"""Phân quyền xem lớp học phần qua HTTP: danh sách lớp và lớp của một sinh viên.

Chuyển từ các kịch bản của ``tests/e2e/flows/test_live_api_flow.py`` (script không chạy
trong pytest). Chỉ gồm những kịch bản mà test hiện có chưa kiểm tra qua HTTP: sinh viên và
admin gọi ``GET /courses``, giảng viên gọi ``GET /students/{id}/courses``. Các kịch bản còn
lại (401, sinh viên xem lớp của sinh viên khác bị 403, giảng viên chỉ thấy lớp của mình,
lọc, 404) đã có ở ``test_courses.py`` và ``test_course_filter_and_student_endpoints.py``.

Dùng ``app`` thật, thay ``get_session`` bằng SQLite in-memory và ``get_current_user`` bằng
user cố định để không cần JWT.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session
from app.core.dependencies import Role, get_current_user
from app.main import app
from app.models import Enrollment

from tests.support.fixtures.course_fixtures import make_course
from tests.support.fixtures.user_fixtures import make_user


@pytest.fixture()
def client(session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded(session) -> dict:
    """Admin, 2 giảng viên, 2 sinh viên; CS101 + CS102 của giảng viên A, MATH201 của B.

    Sinh viên A học CS101 và MATH201; sinh viên B chỉ học CS101.
    """
    users = {
        "admin": make_user(session, "AD001", Role.ADMIN),
        "teacher_a": make_user(session, "GV001", Role.TEACHER),
        "teacher_b": make_user(session, "GV002", Role.TEACHER),
        "student_a": make_user(session, "SV001", Role.STUDENT),
        "student_b": make_user(session, "SV002", Role.STUDENT),
    }
    make_course(session, "CS101", users["teacher_a"])
    make_course(session, "CS102", users["teacher_a"])
    make_course(session, "MATH201", users["teacher_b"])
    enrollments = [("CS101", "student_a"), ("MATH201", "student_a"), ("CS101", "student_b")]
    for course_id, student in enrollments:
        session.add(Enrollment(course_id=course_id, student_id=users[student].user_id))
    session.commit()
    return users


@pytest.mark.parametrize(
    ("caller", "expected_ids"),
    [
        pytest.param("admin", {"CS101", "CS102", "MATH201"}, id="admin-sees-all"),
        pytest.param("student_a", {"CS101", "MATH201"}, id="student-sees-enrolled-only"),
        pytest.param("student_b", {"CS101"}, id="other-student-sees-own-only"),
    ],
)
def test_get_courses_returns_only_visible_courses(client, seeded, caller, expected_ids):
    app.dependency_overrides[get_current_user] = lambda: seeded[caller]

    response = client.get("/courses")

    assert response.status_code == 200, response.text
    assert {course["course_id"] for course in response.json()} == expected_ids


@pytest.mark.parametrize(
    ("caller", "student", "expected_status", "expected_ids"),
    [
        pytest.param("teacher_a", "student_a", 200, {"CS101"}, id="teacher-a-sees-own-part"),
        pytest.param("teacher_b", "student_a", 200, {"MATH201"}, id="teacher-b-sees-own-part"),
        pytest.param("teacher_b", "student_b", 403, None, id="teacher-b-not-their-student"),
    ],
)
def test_teacher_views_student_courses_only_within_own_courses(
    client, seeded, caller, student, expected_status, expected_ids
):
    app.dependency_overrides[get_current_user] = lambda: seeded[caller]

    response = client.get(f"/students/{seeded[student].user_id}/courses")

    assert response.status_code == expected_status, response.text
    if expected_ids is not None:
        assert {course["course_id"] for course in response.json()} == expected_ids
