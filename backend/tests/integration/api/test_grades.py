"""B2: HTTP grade table and XLSX export must share the same computed values."""

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.main import app
from tests.support.fixtures.builders import (
    make_enrollment,
    make_lesson,
    make_problem,
    make_submission,
    make_testcase,
)

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.course_fixtures",
    "tests.support.fixtures.user_fixtures",
)


def test_grade_api_and_xlsx_export_match_after_manual_override(
    session, course, owner_teacher, student
):
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: owner_teacher
    client = TestClient(app)
    lesson = make_lesson(session, course)
    problem = make_problem(session, lesson, total_number_testcase=2)
    make_testcase(session, problem, is_sample=True)
    make_testcase(session, problem, input_value="[[1, 2], 3]", expected_output="[0, 1]")
    submission = make_submission(session, problem, student, passed_count=1, status="wrong_answer")
    make_enrollment(session, course, student)
    session.commit()

    before = client.get(f"/courses/{course.course_id}")
    assert before.status_code == 200, before.text
    assert before.json()["grades"][0]["session_totals"][str(lesson.lesson_id)] == 5.0

    override = client.patch(f"/submissions/{submission.submission_id}", json={"manual_score": 8.5})
    assert override.status_code == 200, override.text

    after = client.get(f"/courses/{course.course_id}")
    assert after.json()["grades"][0]["overall_score"] == 8.5
    assert after.json()["grades"][0]["session_totals"][str(lesson.lesson_id)] == 8.5

    exported = client.get(f"/courses/{course.course_id}/grades/export")
    assert exported.status_code == 200, exported.text
    sheet = load_workbook(BytesIO(exported.content), data_only=True).active
    assert sheet.cell(row=2, column=sheet.max_column).value == 8.5
    app.dependency_overrides.clear()
