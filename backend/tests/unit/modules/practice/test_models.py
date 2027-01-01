"""Ràng buộc khoá ngoại và unique của các bảng khu luyện tập.

Dùng ``fk_session`` (SQLite bật kiểm tra khoá ngoại) để CASCADE/RESTRICT/SET NULL chạy
thật như trên PostgreSQL.
"""

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.models import (
    Course,
    DailyProblem,
    Problem,
    ProblemSolve,
    RoadmapItem,
    RoadmapStage,
    StreakDay,
    StudentStage,
)
from app.modules.courses.service import delete_course
from tests.support.fixtures.builders import (
    make_course,
    make_daily_problem,
    make_enrollment,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_streak_day,
    make_submission,
    make_user,
)
from tests.support.fixtures.user_fixtures import vn

pytest_plugins = ("tests.support.fixtures.db_fixtures",)


@pytest.fixture()
def student(fk_session: Session):
    return make_user(fk_session, "6451000001", Role.STUDENT)


def test_deleting_problem_cascades_solves(fk_session: Session, student):
    problem = make_problem(fk_session)
    kept = make_problem(fk_session, title="Kept")
    make_solve(fk_session, student, problem)
    make_solve(fk_session, student, kept)
    fk_session.commit()
    kept_id = kept.problem_id

    fk_session.delete(problem)
    fk_session.commit()

    assert fk_session.exec(select(ProblemSolve.problem_id)).all() == [kept_id]


def test_deleting_problem_in_stage_is_rejected(fk_session: Session):
    problem = make_problem(fk_session)
    make_stage_item(fk_session, make_stage(fk_session, 1), problem, "practice")
    fk_session.commit()
    problem_id = problem.problem_id

    fk_session.delete(problem)
    with pytest.raises(IntegrityError):
        fk_session.commit()
    fk_session.rollback()

    assert fk_session.get(Problem, problem_id) is not None


def test_problem_belongs_to_one_stage_only(fk_session: Session):
    problem = make_problem(fk_session)
    make_stage_item(fk_session, make_stage(fk_session, 1), problem, "practice")
    second_stage = make_stage(fk_session, 2)

    with pytest.raises(IntegrityError):
        make_stage_item(fk_session, second_stage, problem, "apply")


def test_deleting_bank_problem_clears_source_of_copies(fk_session: Session):
    teacher = make_user(fk_session, "GV001", Role.TEACHER)
    lesson = make_lesson(fk_session, make_course(fk_session, teacher, "C1"))
    bank = make_problem(fk_session)
    copy = make_problem(fk_session, lesson, source_problem_id=bank.problem_id)
    fk_session.commit()

    fk_session.delete(bank)
    fk_session.commit()

    fk_session.refresh(copy)
    assert copy.source_problem_id is None


def test_force_delete_course_with_solved_problem_succeeds(fk_session: Session, student):
    admin = make_user(fk_session, "AD001", Role.ADMIN)
    teacher = make_user(fk_session, "GV001", Role.TEACHER)
    course = make_course(fk_session, teacher, "C1")
    problem = make_problem(fk_session, make_lesson(fk_session, course))
    make_enrollment(fk_session, course, student)
    make_submission(fk_session, problem, student, status="accepted")
    make_solve(fk_session, student, problem)
    fk_session.commit()

    delete_course("C1", fk_session, admin, force=True)

    assert fk_session.get(Course, "C1") is None
    assert fk_session.exec(select(ProblemSolve)).all() == []


def test_deleting_stage_cascades_items_and_student_stages(fk_session: Session, student):
    problem = make_problem(fk_session)
    stage = make_stage(fk_session, 1)
    make_stage_item(fk_session, stage, problem, "practice")
    fk_session.add(StudentStage(
        student_id=student.user_id, stage_id=stage.stage_id, unlocked_at=vn(2026, 1, 1)
    ))
    fk_session.commit()
    problem_id = problem.problem_id

    fk_session.delete(stage)
    fk_session.commit()

    assert fk_session.exec(select(RoadmapItem)).all() == []
    assert fk_session.exec(select(StudentStage)).all() == []
    assert fk_session.get(Problem, problem_id) is not None


def test_solve_is_unique_per_student_and_problem(fk_session: Session, student):
    problem = make_problem(fk_session)
    make_solve(fk_session, student, problem)
    fk_session.expunge_all()

    with pytest.raises(IntegrityError):
        make_solve(fk_session, student, problem)


def test_defaults_of_new_columns(fk_session: Session, student):
    problem = make_problem(fk_session)
    submission = make_submission(fk_session, problem, student)
    solve = make_solve(fk_session, student, problem)
    stage = RoadmapStage(position=1, title_vi="Khởi động", title_en="Warm-up")
    fk_session.add(stage)
    fk_session.commit()

    assert problem.practice_enabled is True
    assert (problem.source_problem_id, problem.testcases_updated_at) == (None, None)
    assert (submission.total_testcases, submission.queued_at) == (None, None)
    assert solve.counts_for_streak is True
    assert stage.status == "draft"
    assert (stage.summary_vi, stage.summary_en, stage.reading_vi, stage.reading_en) == ("",) * 4


def test_deleting_problem_cascades_daily_problem_but_keeps_streak_day(fk_session: Session, student):
    problem = make_problem(fk_session)
    make_daily_problem(fk_session, student, problem, date(2026, 1, 10))
    make_streak_day(fk_session, student, date(2026, 1, 10))
    fk_session.commit()

    fk_session.delete(problem)
    fk_session.commit()

    assert fk_session.exec(select(DailyProblem)).all() == []
    assert [row.day for row in fk_session.exec(select(StreakDay))] == [date(2026, 1, 10)]


def test_force_delete_course_with_daily_problem_keeps_streak(fk_session: Session, student):
    admin = make_user(fk_session, "AD001", Role.ADMIN)
    teacher = make_user(fk_session, "GV001", Role.TEACHER)
    course = make_course(fk_session, teacher, "C1")
    problem = make_problem(fk_session, make_lesson(fk_session, course))
    make_submission(fk_session, problem, student, status="accepted")
    make_daily_problem(fk_session, student, problem, date(2026, 1, 10))
    make_streak_day(fk_session, student, date(2026, 1, 10))
    fk_session.commit()

    delete_course("C1", fk_session, admin, force=True)

    assert fk_session.get(Course, "C1") is None
    assert fk_session.exec(select(DailyProblem)).all() == []
    assert len(fk_session.exec(select(StreakDay)).all()) == 1


def test_defaults_of_streak_day(fk_session: Session, student):
    fk_session.add(StreakDay(student_id=student.user_id, day=date(2026, 1, 1), kind="solved"))
    fk_session.commit()

    assert fk_session.exec(select(StreakDay)).one().late is False
