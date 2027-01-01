"""Điều kiện "bài ngân hàng dùng được để luyện"."""

import pytest
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.models import Problem, Testcase
from app.modules.practice.eligibility import eligible_problem_filters
from tests.support.fixtures.builders import (
    make_course,
    make_lesson,
    make_problem,
    make_testcase,
    make_user,
)

pytest_plugins = ("tests.support.fixtures.db_fixtures",)


def _eligible_ids(session: Session) -> list[int]:
    return list(session.exec(
        select(Problem.problem_id).where(*eligible_problem_filters()).order_by(Problem.problem_id)
    ))


def test_bank_problem_with_testcases_is_listed_once(fk_session: Session):
    problem = make_problem(fk_session)
    make_testcase(fk_session, problem)
    make_testcase(fk_session, problem, is_sample=True)

    assert _eligible_ids(fk_session) == [problem.problem_id]


def test_course_problem_is_not_eligible(fk_session: Session):
    teacher = make_user(fk_session, "GV001", Role.TEACHER)
    lesson = make_lesson(fk_session, make_course(fk_session, teacher, "C1"))
    make_testcase(fk_session, make_problem(fk_session, lesson))

    assert _eligible_ids(fk_session) == []


def test_disabled_problem_is_not_eligible(fk_session: Session):
    make_testcase(fk_session, make_problem(fk_session, practice_enabled=False))

    assert _eligible_ids(fk_session) == []


@pytest.mark.parametrize("declared", [0, 10])
def test_problem_without_testcase_rows_is_not_eligible(fk_session: Session, declared):
    # Testcase của bài khác không được tính cho bài này
    other = make_problem(fk_session, title="Other")
    make_testcase(fk_session, other)
    make_problem(fk_session, total_number_testcase=declared)

    assert _eligible_ids(fk_session) == [other.problem_id]


def test_filters_work_when_query_already_joins_testcase(fk_session: Session):
    testcase = make_testcase(fk_session, make_problem(fk_session))
    make_testcase(fk_session, make_problem(fk_session, title="Off", practice_enabled=False))

    found = fk_session.exec(
        select(Testcase.testcase_id)
        .join(Problem, Problem.problem_id == Testcase.problem_id)
        .where(*eligible_problem_filters())
    ).all()

    assert found == [testcase.testcase_id]
