"""PostgreSQL-only smoke test for the window-function grade query.

The normal test suite deliberately uses isolated SQLite databases. This file is
run by the CI PostgreSQL job against the migrated service database.
"""

import os
import uuid

import pytest
from sqlmodel import Session

from app.core.database import engine
from app.core.dependencies import Role
from app.modules.courses.grade_service import best_grade_scores, graded_score
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_lesson,
    make_problem,
    make_submission,
    make_testcase,
    make_user,
)


def test_best_grade_scores_runs_on_postgresql_window_function():
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")

    course_id = f"PG{uuid.uuid4().hex[:10]}"
    with Session(engine) as session:
        teacher = make_user(session, str(uuid.uuid4()), Role.TEACHER)
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        course = make_course(session, teacher, course_id)
        lesson = make_lesson(session, course)
        problem = make_problem(session, lesson, total_number_testcase=2)
        make_testcase(session, problem)
        make_testcase(session, problem, input_value="[[1, 2], 3]", expected_output="[0, 1]")
        make_enrollment(session, course, student)
        make_submission(session, problem, student, passed_count=1, status="wrong_answer")
        session.commit()

        rows = best_grade_scores(session, [problem.problem_id], [student.user_id])
        assert graded_score(problem, rows[(student.user_id, problem.problem_id)]) == 5.0
