"""tools/clear_problems.py: xoá đề cũ theo đúng thứ tự khoá ngoại, mặc định chỉ chạy thử.

Dùng ``fk_session`` (SQLite bật khoá ngoại như Postgres) để xoá sai thứ tự là lỗi ngay.
"""
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlmodel import Session, func, select

from app.core.dependencies import Role
from app.models import AIReviewUsage, Lesson, Problem, ProblemTag, Submission, Tag
from app.models import Testcase as CaseRow
from tests.support.fixtures.builders import (
    VN_TZ,
    make_course,
    make_lesson,
    make_problem,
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
