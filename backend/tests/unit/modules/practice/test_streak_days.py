"""Ghi nhận ngày có lửa cùng lúc với tiến độ (app/modules/practice/progress.py)."""

import logging
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.models import ProblemSolve, StreakDay, Submission, User
from app.modules.practice import progress
from tests.support.fixtures.builders import (
    make_course,
    make_daily_problem,
    make_lesson,
    make_problem,
    make_solve,
    make_streak_day,
    make_submission,
    make_user,
)
from tests.support.query_counter import count_queries

# 00:00:00 ngày 10/01 giờ VN; giờ thật của hệ thống là UTC nên ngày UTC vẫn là 09/01
NOW = datetime(2026, 1, 9, 17, 0, tzinfo=UTC)
TODAY = date(2026, 1, 10)
MIDNIGHT = NOW


@pytest.fixture(autouse=True)
def _fixed_now(monkeypatch):
    monkeypatch.setattr(progress, "now_utc", lambda: NOW)


@pytest.fixture()
def student(session: Session) -> User:
    return make_user(session, "6451000001", Role.STUDENT)


@pytest.fixture()
def lesson(session: Session):
    return make_lesson(session, make_course(session, make_user(session, "GV001", Role.TEACHER), "C1"))


def _accept(session: Session, student: User, problem, at: datetime) -> Submission:
    return make_submission(session, problem, student, status="accepted", submitted_datetime=at)


def _recorded(session: Session, student: User) -> dict[date, tuple[str, bool]]:
    session.expire_all()
    rows = session.exec(select(StreakDay).where(StreakDay.student_id == student.user_id))
    return {row.day: (row.kind, row.late) for row in rows}


def _sync(session: Session, student: User) -> dict[date, tuple[str, bool]]:
    progress.sync_progress(session, student.user_id)
    return _recorded(session, student)


# ---------- Ngày solved ----------
@pytest.mark.parametrize("submitted,day", [
    (MIDNIGHT - timedelta(seconds=1), TODAY - timedelta(days=1)),
    (MIDNIGHT, TODAY),
])
def test_day_follows_vietnam_submit_time(session, student, submitted, day):
    _accept(session, student, make_problem(session), submitted)

    assert _sync(session, student) == {day: ("solved", False)}


@pytest.mark.parametrize("days_ago,late", [(0, False), (1, False), (2, True), (9, True)])
def test_late_means_before_yesterday_in_vietnam(session, student, days_ago, late):
    _accept(session, student, make_problem(session), MIDNIGHT - timedelta(days=days_ago))

    assert _sync(session, student) == {TODAY - timedelta(days=days_ago): ("solved", late)}


def test_now_is_read_once_per_write(session, student, monkeypatch):
    """Qua nửa đêm giữa lúc ghi thì mọi dòng vẫn dùng chung một mốc "hôm qua"."""
    times = iter([NOW, NOW + timedelta(days=1)])
    monkeypatch.setattr(progress, "now_utc", lambda: next(times))
    for days_ago in (1, 2):
        _accept(session, student, make_problem(session), MIDNIGHT - timedelta(days=days_ago))

    assert _sync(session, student) == {
        TODAY - timedelta(days=1): ("solved", False), TODAY - timedelta(days=2): ("solved", True),
    }


def test_result_arriving_after_midnight_counts_for_the_submit_day(session, engine, student):
    submission = make_submission(
        session, make_problem(session), student,
        status="processing", submitted_datetime=MIDNIGHT - timedelta(minutes=1),
    )
    assert _sync(session, student) == {}
    submission.status = "accepted"
    session.commit()

    progress.record_accepted(submission.submission_id, engine)

    assert _recorded(session, student) == {TODAY - timedelta(days=1): ("solved", False)}


def test_solving_again_adds_no_day(session, student):
    problem = make_problem(session)
    _accept(session, student, problem, MIDNIGHT - timedelta(days=1))
    _accept(session, student, problem, MIDNIGHT)

    assert set(_sync(session, student)) == {TODAY - timedelta(days=1)}


def test_class_copy_of_a_solved_problem_adds_no_day(session, student, lesson):
    bank = make_problem(session)
    copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
    _accept(session, student, bank, MIDNIGHT - timedelta(days=1))
    _accept(session, student, copy, MIDNIGHT)

    assert set(_sync(session, student)) == {TODAY - timedelta(days=1)}


def test_class_only_problem_lights_the_day(session, student, lesson):
    _accept(session, student, make_problem(session, lesson), MIDNIGHT)

    assert _sync(session, student) == {TODAY: ("solved", False)}


def test_solve_not_counting_for_streak_adds_no_day(session, student):
    problem = make_problem(session)
    make_solve(session, student, problem, at=MIDNIGHT).counts_for_streak = False
    # Kể cả khi mốc lùi về sớm hơn: cờ của dòng cũ giữ nguyên
    _accept(session, student, problem, MIDNIGHT - timedelta(days=1))

    assert _sync(session, student) == {}


def test_regrade_moving_solve_back_keeps_old_day_and_adds_new(session, student):
    problem = make_problem(session)
    _accept(session, student, problem, MIDNIGHT)
    older = make_submission(
        session, problem, student,
        status="internal_error", submitted_datetime=MIDNIGHT - timedelta(days=3),
    )
    assert set(_sync(session, student)) == {TODAY}

    older.status = "accepted"
    session.commit()

    assert _sync(session, student) == {
        TODAY: ("solved", False), TODAY - timedelta(days=3): ("solved", True),
    }


def test_several_problems_in_one_day_make_one_row(session, student):
    for hour in range(3):
        _accept(session, student, make_problem(session), MIDNIGHT + timedelta(hours=hour))

    assert _sync(session, student) == {TODAY: ("solved", False)}


def test_failed_submissions_and_other_students_add_no_day(session, student):
    problem = make_problem(session)
    for status in ("wrong_answer", "pending", "internal_error"):
        make_submission(session, problem, student, status=status, submitted_datetime=MIDNIGHT)
    _accept(session, make_user(session, "6451000002", Role.STUDENT), problem, MIDNIGHT)

    assert _sync(session, student) == {}


# ---------- Ngày review ----------
def _review(session: Session, student: User, day: date = TODAY):
    """Bài đã giải từ lâu (không cho lửa), được giao ôn vào ``day``."""
    problem = make_problem(session)
    solve = make_solve(session, student, problem, at=MIDNIGHT - timedelta(days=40))
    solve.counts_for_streak = False
    make_daily_problem(session, student, problem, day, source="review")
    return problem


@pytest.mark.parametrize("offset,lit", [(-1, False), (0, True), (1, True), (2, False)])
def test_review_counts_on_its_day_and_the_next(session, student, offset, lit):
    assigned = TODAY - timedelta(days=2)
    submitted_day = assigned + timedelta(days=offset)
    problem = _review(session, student, assigned)
    # Cả hai đầu của ngày nộp theo giờ VN
    start = MIDNIGHT + (submitted_day - TODAY)
    _accept(session, student, problem, start)
    _accept(session, student, problem, start + timedelta(days=1, seconds=-1))

    late = submitted_day < TODAY - timedelta(days=1)
    assert _sync(session, student) == ({submitted_day: ("review", late)} if lit else {})


def test_review_solved_through_class_copy_does_not_count(session, student, lesson):
    bank = _review(session, student)
    copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
    _accept(session, student, copy, MIDNIGHT)

    assert _sync(session, student) == {}


def test_review_must_be_accepted_and_assigned_to_this_student(session, student):
    problem = _review(session, student)
    make_submission(session, problem, student, status="wrong_answer", submitted_datetime=MIDNIGHT)
    other = make_user(session, "6451000002", Role.STUDENT)
    make_solve(session, other, problem, at=MIDNIGHT - timedelta(days=40)).counts_for_streak = False
    _accept(session, other, problem, MIDNIGHT)

    assert _sync(session, student) == {}
    assert _sync(session, other) == {}


def test_daily_problem_of_another_source_is_not_a_review(session, student):
    problem = make_problem(session)
    make_solve(session, student, problem, at=MIDNIGHT - timedelta(days=40)).counts_for_streak = False
    make_daily_problem(session, student, problem, TODAY, source="bank")
    _accept(session, student, problem, MIDNIGHT)

    assert _sync(session, student) == {}


def test_review_becomes_solved_and_keeps_late(session, student):
    for day, late in ((TODAY, False), (TODAY - timedelta(days=1), True)):
        make_streak_day(session, student, day, kind="review", late=late)
    for days_ago in (0, 1):
        _accept(session, student, make_problem(session), MIDNIGHT - timedelta(days=days_ago))

    assert _sync(session, student) == {
        TODAY: ("solved", False), TODAY - timedelta(days=1): ("solved", True),
    }


def test_solved_never_becomes_review(session, student):
    _accept(session, student, _review(session, student), MIDNIGHT)
    _accept(session, student, make_problem(session), MIDNIGHT)
    assert _sync(session, student) == {TODAY: ("solved", False)}

    # Hai bên cùng ghi: dòng review tới sau cũng không hạ được solved
    progress._save_streak_days(session, student.user_id, {TODAY: "review"})
    session.commit()

    assert _recorded(session, student) == {TODAY: ("solved", False)}


# ---------- Bù và lỗi ----------
def test_write_locks_student_and_reads_again_first(session, student):
    """Thiếu khoá hoặc dùng lại kết quả đọc trước khi khoá thì hai worker ghi dựa trên dữ liệu cũ."""
    make_solve(session, student, make_problem(session), at=MIDNIGHT)
    session.commit()
    log: list[str] = []

    def on_execute(state):
        if state.is_insert:
            log.append(f"write {state.statement.table.name}")
            return
        # SQLite bỏ FOR UPDATE khỏi câu lệnh nên phải xem bản dịch cho PostgreSQL
        sql = str(state.statement.compile(dialect=postgresql.dialect()))
        table = sql.split("FROM ", 1)[1].split()[0].strip('"')
        if " FOR " in sql:
            log.append(f"{table}: FOR {sql.rsplit(' FOR ', 1)[1]}")
        elif table in ("daily_problem", "problem_solve", "streak_day"):
            log.append(f"read {table}")

    event.listen(session, "do_orm_execute", on_execute)
    try:
        progress.sync_progress(session, student.user_id)
    finally:
        event.remove(session, "do_orm_execute", on_execute)

    reads = ["read daily_problem", "read problem_solve", "read streak_day"]
    assert log == [*reads, "user: FOR NO KEY UPDATE", *reads, "write streak_day"]
    assert _recorded(session, student) == {TODAY: ("solved", False)}


def test_second_sync_only_reads(session, engine, student):
    _accept(session, student, make_problem(session), MIDNIGHT)
    _accept(session, student, _review(session, student), MIDNIGHT - timedelta(days=1))
    _accept(session, student, _review(session, student, TODAY - timedelta(days=3)),
            MIDNIGHT - timedelta(days=3))
    before = _sync(session, student)
    assert len(before) == 2
    student_id = student.user_id
    session.commit()

    with count_queries(engine) as queries:
        progress.sync_progress(session, student_id)

    assert all(sql.lstrip().upper().startswith("SELECT") for sql in queries.statements)
    assert not [sql for sql in queries.statements if 'FROM user' in sql or 'FROM "user"' in sql]
    assert _recorded(session, student) == before


def test_day_is_kept_when_its_problem_is_deleted(session, student):
    problem = make_problem(session)
    submission = _accept(session, student, problem, MIDNIGHT)
    assert set(_sync(session, student)) == {TODAY}
    for row in (submission, session.exec(select(ProblemSolve)).one()):
        session.delete(row)
    session.flush()
    session.delete(problem)
    session.commit()

    assert set(_sync(session, student)) == {TODAY}


def test_failed_streak_write_keeps_result_and_is_restored(
    session, engine, student, monkeypatch, caplog
):
    submission = _accept(session, student, make_problem(session), MIDNIGHT)
    session.commit()
    submission_id = submission.submission_id

    def fail(*_args):
        raise RuntimeError("boom")

    with monkeypatch.context() as patch, caplog.at_level(logging.ERROR):
        patch.setattr(progress, "_save_streak_days", fail)
        progress.record_accepted(submission_id, engine)

    assert "boom" in caplog.text
    assert _recorded(session, student) == {}
    assert session.get(Submission, submission_id).status == "accepted"
    assert session.exec(select(ProblemSolve)).all() == []
    assert _sync(session, student) == {TODAY: ("solved", False)}


def test_query_count_does_not_grow_with_days(session, engine):
    def measure(code: str, count: int) -> list[int]:
        student = make_user(session, code, Role.STUDENT)
        for days_ago in range(count):
            _accept(session, student, make_problem(session), MIDNIGHT - timedelta(days=days_ago))
            assigned = TODAY - timedelta(days=100 + days_ago)
            _accept(session, student, _review(session, student, assigned),
                    MIDNIGHT - timedelta(days=100 + days_ago))
        session.commit()
        student_id = student.user_id
        counts = []
        for _ in range(2):  # lần đầu có ghi, lần sau chỉ đọc
            with count_queries(engine) as queries:
                progress.sync_progress(session, student_id)
            counts.append(queries.count)
        assert len(_recorded(session, student)) == 2 * count
        return counts

    assert measure("6451000011", 1) == measure("6451000012", 12)
