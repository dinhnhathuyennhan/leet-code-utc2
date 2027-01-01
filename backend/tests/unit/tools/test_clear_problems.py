"""tools/clear_problems.py: xoá đề cũ theo đúng thứ tự khoá ngoại, mặc định chỉ chạy thử.

Dùng ``fk_session`` (SQLite bật khoá ngoại như Postgres) để xoá sai thứ tự là lỗi ngay.
"""
from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlmodel import Session, func, select

from app.core.dependencies import Role
from app.models import (
    AIReviewUsage,
    DailyProblem,
    Lesson,
    Problem,
    ProblemSolve,
    ProblemTag,
    RoadmapItem,
    RoadmapStage,
    StreakDay,
    Submission,
    Tag,
)
from app.models import Testcase as CaseRow
from tests.support.fixtures.builders import (
    VN_TZ,
    make_course,
    make_daily_problem,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_streak_day,
    make_submission,
    make_testcase,
    make_user,
)
from tools.clear_problems import _target_problem_ids, clear_problems, count_targets, main

pytest_plugins = ("tests.support.fixtures.db_fixtures",)


def _count(session: Session, model) -> int:
    return session.exec(select(func.count()).select_from(model)).one()


@pytest.fixture()
def seeded(fk_session: Session) -> dict:
    """Ngân hàng: 1 đề cũ + 1 đề mới. Buổi học: bản sao cũ (có bài nộp, AI review, tag) + bản sao mới."""
    session = fk_session
    teacher = make_user(session, "teacher-1", Role.TEACHER)
    student = make_user(session, "6451071001", Role.STUDENT)
    lesson = make_lesson(session, make_course(session, teacher, "C1"))
    # Bảng tag được nạp sẵn 16 tag v1 khi tạo schema
    tag = session.exec(select(Tag).where(Tag.slug == "array")).one()

    bank_legacy = make_problem(session, title="Bank legacy", signature=None, function_name=None)
    bank_new = make_problem(session, title="Bank new")
    lesson_legacy = make_problem(session, lesson, title="Lesson legacy", signature=None)
    lesson_new = make_problem(session, lesson, title="Lesson new")
    for problem in (bank_legacy, bank_new, lesson_legacy, lesson_new):
        make_testcase(session, problem, is_sample=True)
        make_testcase(session, problem)
        session.add(ProblemTag(problem_id=problem.problem_id, tag_id=tag.tag_id))
    submission = make_submission(session, lesson_legacy, student)
    make_submission(session, lesson_new, student)
    session.add(AIReviewUsage(
        student_id=student.user_id, problem_id=lesson_legacy.problem_id,
        submission_id=submission.submission_id, attempt_no=1,
        created_at=datetime(2026, 1, 10, tzinfo=VN_TZ),
    ))
    lesson.total_number_assignment = 2
    session.add(lesson)
    session.commit()
    return {
        "lesson_id": lesson.lesson_id,
        "kept": {bank_new.problem_id, lesson_new.problem_id},
        "legacy": {bank_legacy.problem_id, lesson_legacy.problem_id},
    }


def test_dry_run_counts_legacy_problems_and_changes_nothing(fk_session: Session, seeded: dict) -> None:
    counts = clear_problems(fk_session, apply=False)

    assert counts.problems == 2
    assert (counts.bank_problems, counts.lesson_problems, counts.lessons) == (1, 1, 1)
    assert (counts.testcases, counts.submissions, counts.ai_review_usages, counts.problem_tags) == (4, 1, 1, 2)
    # Rollback: DB nguyên vẹn
    assert _count(fk_session, Problem) == 4
    assert _count(fk_session, CaseRow) == 8
    assert _count(fk_session, Submission) == 2
    assert _count(fk_session, AIReviewUsage) == 1
    assert fk_session.get(Lesson, seeded["lesson_id"]).total_number_assignment == 2


def test_apply_deletes_only_legacy_problems_and_recounts_lesson(fk_session: Session, seeded: dict) -> None:
    clear_problems(fk_session, apply=True)
    fk_session.expire_all()

    remaining = set(fk_session.exec(select(Problem.problem_id)).all())
    assert remaining == seeded["kept"]
    assert _count(fk_session, CaseRow) == 4
    assert _count(fk_session, Submission) == 1
    assert _count(fk_session, AIReviewUsage) == 0
    assert _count(fk_session, ProblemTag) == 2
    assert fk_session.exec(select(Tag).where(Tag.slug == "array")).one()
    assert fk_session.get(Lesson, seeded["lesson_id"]).total_number_assignment == 1
    assert count_targets(fk_session).problems == 0


def test_apply_all_deletes_every_problem(fk_session: Session, seeded: dict) -> None:
    counts = clear_problems(fk_session, include_all=True, apply=True)
    fk_session.expire_all()

    assert counts.problems == 4
    assert _count(fk_session, Problem) == 0
    assert _count(fk_session, CaseRow) == 0
    assert _count(fk_session, Submission) == 0
    assert fk_session.get(Lesson, seeded["lesson_id"]).total_number_assignment == 0


def test_sql_null_and_json_null_signatures_are_both_legacy() -> None:
    """Script chạy trên DB chưa qua migration c6d7e8f9a0b1 (``signature`` còn nullable):
    đề thêm cột bằng migration là SQL NULL, ORM ghi None thành JSON ``null``. Schema test
    đã NOT NULL nên dựng bảng ``problem`` tối thiểu theo trạng thái cũ."""
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE problem (problem_id INTEGER PRIMARY KEY, signature JSON)"))
        conn.execute(text(
            "INSERT INTO problem VALUES (1, NULL), (2, 'null'), "
            "(3, '{\"function_name\":\"f\",\"params\":[],\"return_type\":\"int\"}')"
        ))
        assert set(conn.execute(_target_problem_ids(False)).scalars()) == {1, 2}
        assert set(conn.execute(_target_problem_ids(True)).scalars()) == {1, 2, 3}
    engine.dispose()


def test_nothing_to_clear_is_a_no_op(fk_session: Session) -> None:
    counts = clear_problems(fk_session, apply=True)

    assert counts.problems == 0


def test_cli_defaults_to_dry_run(monkeypatch: pytest.MonkeyPatch, fk_session: Session, seeded: dict, capsys) -> None:
    monkeypatch.setattr("app.core.database.engine", fk_session.get_bind())

    assert main([]) == 0
    output = capsys.readouterr().out

    assert "Sẽ xoá" in output and "chạy thử" in output
    assert _count(fk_session, Problem) == 4


@pytest.fixture()
def practice(fk_session: Session, seeded: dict) -> dict:
    """Đề cũ và đề mới cùng nằm trong một chặng, mỗi đề đã có người giải."""
    student = make_user(fk_session, "6451071002", Role.STUDENT)
    stage = make_stage(fk_session, 1)
    for day, title in enumerate(("Bank legacy", "Bank new"), start=10):
        problem = fk_session.exec(select(Problem).where(Problem.title == title)).one()
        make_stage_item(fk_session, stage, problem, "practice")
        make_solve(fk_session, student, problem)
        make_daily_problem(fk_session, student, problem, date(2026, 1, day))
        make_streak_day(fk_session, student, date(2026, 1, day))
    fk_session.commit()
    return seeded


def test_dry_run_counts_practice_rows_and_keeps_them(fk_session: Session, practice: dict) -> None:
    counts = clear_problems(fk_session, apply=False)

    assert (counts.roadmap_items, counts.problem_solves, counts.daily_problems) == (1, 1, 1)
    assert _count(fk_session, RoadmapItem) == 2
    assert _count(fk_session, ProblemSolve) == 2
    assert _count(fk_session, DailyProblem) == 2


def test_apply_removes_practice_rows_of_deleted_problems_only(
    fk_session: Session, practice: dict
) -> None:
    clear_problems(fk_session, apply=True)

    assert set(fk_session.exec(select(Problem.problem_id)).all()) == practice["kept"]
    assert set(fk_session.exec(select(RoadmapItem.problem_id)).all()) <= practice["kept"]
    assert set(fk_session.exec(select(ProblemSolve.problem_id)).all()) <= practice["kept"]
    assert set(fk_session.exec(select(DailyProblem.problem_id)).all()) <= practice["kept"]
    assert (_count(fk_session, RoadmapItem), _count(fk_session, ProblemSolve)) == (1, 1)
    assert _count(fk_session, DailyProblem) == 1

    counts = clear_problems(fk_session, include_all=True, apply=True)

    assert (counts.roadmap_items, counts.problem_solves, counts.daily_problems) == (1, 1, 1)
    assert (_count(fk_session, RoadmapItem), _count(fk_session, ProblemSolve)) == (0, 0)
    assert _count(fk_session, DailyProblem) == 0
    # Lịch sử lửa được giữ dù đề bị xoá
    assert _count(fk_session, StreakDay) == 2
    assert _count(fk_session, RoadmapStage) == 1


def test_cli_prints_practice_counts(
    monkeypatch: pytest.MonkeyPatch, fk_session: Session, practice: dict, capsys
) -> None:
    monkeypatch.setattr("app.core.database.engine", fk_session.get_bind())

    assert main(["--all"]) == 0
    output = capsys.readouterr().out

    assert "bài trong chặng: 2" in output
    assert "lượt đã giải:   2" in output
    assert "bài hôm nay:    2" in output


@pytest.mark.parametrize(
    "missing",
    [("daily_problem",), ("daily_problem", "roadmap_item", "problem_solve")],
    ids=["before-daily-problem", "before-practice"],
)
def test_database_without_practice_tables_still_works(
    fk_session: Session, seeded: dict, missing: tuple[str, ...]
) -> None:
    """Script chạy cả trên DB chưa có migration khu luyện tập (docs/problem-data-reset-guide.md)."""
    for table in missing:
        fk_session.execute(text(f"DROP TABLE {table}"))
    fk_session.commit()

    counts = clear_problems(fk_session, apply=True)

    assert counts.problems == 2
    assert (counts.roadmap_items, counts.problem_solves, counts.daily_problems) == (0, 0, 0)
    assert set(fk_session.exec(select(Problem.problem_id)).all()) == seeded["kept"]
