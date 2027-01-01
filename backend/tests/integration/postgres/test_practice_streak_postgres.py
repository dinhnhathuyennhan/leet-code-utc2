"""Ghi ngày có lửa trên PostgreSQL thật: hai worker, nhiều tab và lúc bài ngân hàng bị xoá.

SQLite bỏ qua ``FOR UPDATE`` nên các tình huống đua chỉ kiểm tra được ở job PostgreSQL của CI.
Mỗi test giữ một transaction chưa commit, xác nhận bên kia đang chờ khoá rồi mới commit.
"""

import logging
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.core.utils.datetime_utils import VN_TZ, as_utc
from app.models import Problem, ProblemSolve, StreakDay, Submission, User
from app.modules.practice import progress
from app.modules.problems import service as problem_service
from tests.integration.postgres.concurrency import (
    Task,
    pause_after,
    private_database,
    start,
    wait_until_blocked,
)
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

TODAY = date(2026, 3, 15)
NOON = datetime(2026, 3, 15, 12, tzinfo=VN_TZ)
LONG_AGO = datetime(2026, 1, 10, 23, 59, 59, 123456, tzinfo=VN_TZ)


@pytest.fixture()
def database() -> Iterator[Engine]:
    with private_database("practice_streak") as engine:
        yield engine


@pytest.fixture(autouse=True)
def set_now(monkeypatch):
    """Đặt giờ lúc ghi ngày có lửa, quyết định cột ``late``."""

    def set_(now: datetime) -> None:
        monkeypatch.setattr(progress, "now_utc", lambda: now.astimezone(UTC))

    set_(NOON)
    return set_


@pytest.fixture()
def student_id(database: Engine) -> uuid.UUID:
    with Session(database) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        session.commit()
        return student.user_id


def _accept_new(
    database: Engine, student_id: uuid.UUID, at: datetime = NOON, problem_id: int | None = None
) -> int:
    """Bài nộp ``accepted`` chưa ghi tiến độ, của bài ngân hàng mới nếu không có ``problem_id``."""
    with Session(database) as session:
        problem = make_problem(session) if problem_id is None else session.get(Problem, problem_id)
        submission = make_submission(
            session, problem, session.get(User, student_id),
            status="accepted", submitted_datetime=at,
        )
        session.commit()
        return submission.submission_id


def _assign_review(database: Engine, student_id: uuid.UUID) -> int:
    """Bài ôn giao hôm nay; lần giải trước không tính lửa để chỉ còn lửa của việc ôn."""
    with Session(database) as session:
        student, problem = session.get(User, student_id), make_problem(session)
        make_solve(session, student, problem, LONG_AGO).counts_for_streak = False
        make_daily_problem(session, student, problem, TODAY, "review")
        session.commit()
        return problem.problem_id


def _days(database: Engine, student_id: uuid.UUID) -> dict[date, tuple[str, bool]]:
    with Session(database) as session:
        rows = session.exec(select(StreakDay).where(StreakDay.student_id == student_id)).all()
        return {row.day: (row.kind, row.late) for row in rows}


def _solves(database: Engine, student_id: uuid.UUID) -> dict[int, tuple[datetime, bool]]:
    with Session(database) as session:
        rows = session.exec(select(ProblemSolve).where(ProblemSolve.student_id == student_id)).all()
        return {row.problem_id: (as_utc(row.first_solved_at), row.counts_for_streak) for row in rows}


def _assert_waiting_for_student(queries: list[str]) -> None:
    """Bên bị chặn đang xếp hàng ở dòng ``user``, chưa ghi gì."""
    assert all('FROM "user"' in query and "FOR NO KEY UPDATE" in query for query in queries), queries


# ─── Hai worker, nhiều tab ────────────────────────────────────────────────────


def test_two_workers_recording_the_same_day(database, student_id, caplog):
    _accept_new(database, student_id)
    with Session(database) as first:
        progress._sync(first, student_id)
        later = _accept_new(database, student_id, NOON + timedelta(hours=1))
        second = Task(lambda: progress.record_accepted(later, database))
        _assert_waiting_for_student(wait_until_blocked(database))
        first.commit()
    second.result()

    assert _days(database, student_id) == {TODAY: ("solved", False)}
    assert len(_solves(database, student_id)) == 2
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]


@pytest.mark.parametrize("first_kind", ["review", "solved"])
def test_review_and_solved_on_the_same_day(database, student_id, set_now, caplog, first_kind):
    """Commit theo thứ tự nào cũng thành ``solved``; ``late`` giữ như lúc ghi lần đầu."""
    review_id = _assign_review(database, student_id)
    problem_ids = [review_id, None] if first_kind == "review" else [None, review_id]
    _accept_new(database, student_id, problem_id=problem_ids[0])
    with Session(database) as first:
        progress._sync(first, student_id)
        assert first.exec(select(StreakDay.kind)).all() == [first_kind]
        # Bên thứ hai ghi muộn ba ngày: nếu ghi đè thì late sẽ thành true
        set_now(NOON + timedelta(days=3))
        submission_id = _accept_new(database, student_id, problem_id=problem_ids[1])
        second = Task(lambda: progress.record_accepted(submission_id, database))
        _assert_waiting_for_student(wait_until_blocked(database))
        first.commit()
    second.result()

    assert _days(database, student_id) == {TODAY: ("solved", False)}
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]


@pytest.mark.parametrize("missing", ["solves and days", "review day only"])
def test_tabs_syncing_missing_days_together(database, student_id, missing):
    """Bốn tab cùng thấy thiếu rồi cùng chờ khoá: tab đầu ghi, các tab sau đọc lại và không ghi gì."""
    if missing == "review day only":
        _accept_new(database, student_id, problem_id=_assign_review(database, student_id))
        tables, expected = ["streak_day"], {TODAY: ("review", False)}
    else:
        for days_ago in (0, 1, 5):
            _accept_new(database, student_id, NOON - timedelta(days=days_ago))
        tables, expected = ["problem_solve", "streak_day"], {
            TODAY: ("solved", False),
            TODAY - timedelta(days=1): ("solved", False),
            TODAY - timedelta(days=5): ("solved", True),
        }
    inserted: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        if statement.startswith("INSERT INTO "):
            inserted.append(statement.split()[2])

    with Session(database) as blocker:
        blocker.get(User, student_id, with_for_update={"key_share": True})
        event.listen(database, "before_cursor_execute", record)
        tabs = [
            start(database, lambda session: progress.sync_progress(session, student_id))
            for _ in range(4)
        ]
        _assert_waiting_for_student(wait_until_blocked(database, 4))
        blocker.rollback()
    for tab in tabs:
        tab.result()

    assert inserted == tables
    assert _days(database, student_id) == expected


def test_worker_gives_up_when_student_row_is_locked(database, student_id, caplog):
    submission_id = _accept_new(database, student_id)
    with Session(database) as blocker:
        blocker.get(User, student_id, with_for_update={"key_share": True})
        started = time.monotonic()
        with caplog.at_level(logging.ERROR):
            progress.record_accepted(submission_id, database)
        elapsed = time.monotonic() - started

    assert 1.5 <= elapsed < 5
    assert "LockNotAvailable" in caplog.text
    # Kết quả chấm còn nguyên, tiến độ chưa ghi gì, lần mở trang sau bù đủ
    with Session(database) as session:
        assert session.get(Submission, submission_id).status == "accepted"
    assert (_solves(database, student_id), _days(database, student_id)) == ({}, {})
    with Session(database) as session:
        progress.sync_progress(session, student_id)
    assert len(_solves(database, student_id)) == 1
    assert _days(database, student_id) == {TODAY: ("solved", False)}


def test_sync_without_changes_does_not_wait_for_the_lock(database, student_id):
    _accept_new(database, student_id)
    with Session(database) as session:
        progress.sync_progress(session, student_id)
    with Session(database) as blocker, Session(database) as session:
        blocker.get(User, student_id, with_for_update=True)
        session.connection().execute(text("SET LOCAL lock_timeout = '1s'"))
        progress.sync_progress(session, student_id)  # chờ khoá thì ném LockNotAvailable


# ─── Xoá bài ngân hàng có bản sao trên lớp đã giải ────────────────────────────


@pytest.fixture()
def bank_with_copy(database: Engine) -> tuple[int, int]:
    """Bài ngân hàng chưa ai nộp trực tiếp và một bản sao trong lớp; trả về (bài gốc, bản sao)."""
    with Session(database) as session:
        teacher = make_user(session, str(uuid.uuid4()), Role.TEACHER)
        bank = make_problem(session, title="Bank")
        lesson = make_lesson(session, make_course(session, teacher, "CS101"))
        copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
        session.commit()
        return bank.problem_id, copy.problem_id


def _solve_before_streaks(database: Engine, student_id: uuid.UUID, bank_id: int, copy_id: int):
    """Giải bản sao từ trước khi có tính năng lửa: bài gốc đã ghi với cờ ``false``."""
    _accept_new(database, student_id, LONG_AGO, copy_id)
    with Session(database) as session:
        solve = make_solve(
            session, session.get(User, student_id), session.get(Problem, bank_id), LONG_AGO)
        solve.counts_for_streak = False
        session.commit()


def _delete(bank_id: int):
    return lambda session: problem_service.delete_bank_problem(session, bank_id)


def test_deleting_bank_problem_keeps_old_solve_out_of_streak(
    database, student_id, bank_with_copy
):
    """Xoá thật trên PostgreSQL: cờ của từng sinh viên được chuyển sang bản sao, không thêm lửa."""
    bank_id, copy_id = bank_with_copy
    _solve_before_streaks(database, student_id, bank_id, copy_id)
    with Session(database) as session:
        other = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        make_streak_day(session, other, TODAY)
        session.commit()
        other_id = other.user_id
    _accept_new(database, other_id, NOON, copy_id)
    with Session(database) as session:
        progress.sync_progress(session, other_id)
    assert _solves(database, other_id) == {bank_id: (as_utc(NOON), True)}

    with Session(database) as session:
        _delete(bank_id)(session)
        for user_id in (student_id, other_id):
            progress.sync_progress(session, user_id)

    assert _solves(database, student_id) == {copy_id: (as_utc(LONG_AGO), False)}
    assert _solves(database, other_id) == {copy_id: (as_utc(NOON), True)}
    assert _days(database, student_id) == {}
    assert _days(database, other_id) == {TODAY: ("solved", False)}
    with Session(database) as session:
        assert session.get(Problem, bank_id) is None
        assert session.get(Problem, copy_id).source_problem_id is None


def test_sync_during_bank_problem_deletion(database, student_id, bank_with_copy):
    """Mở trang khi Admin đã xoá nhưng chưa commit: chỉ bài mới giải có lửa."""
    bank_id, copy_id = bank_with_copy
    _solve_before_streaks(database, student_id, bank_id, copy_id)
    _accept_new(database, student_id)

    with pause_after(database, "DELETE FROM problem WHERE") as deleting:
        admin = start(database, _delete(bank_id))
        deleting.wait_reached()
        with Session(database) as session:
            progress.sync_progress(session, student_id)
        assert _days(database, student_id) == {TODAY: ("solved", False)}
        deleting.resume()
        admin.result()

    with Session(database) as session:
        progress.sync_progress(session, student_id)
    assert _solves(database, student_id)[copy_id] == (as_utc(LONG_AGO), False)
    assert _days(database, student_id) == {TODAY: ("solved", False)}


def test_bank_problem_deletion_waits_for_sync(database, student_id, bank_with_copy):
    """Tiến độ của bản sao đang ghi dở: Admin chờ rồi chuyển cả bài giải vừa ghi sang bản sao."""
    bank_id, copy_id = bank_with_copy
    _accept_new(database, student_id, NOON, copy_id)

    with Session(database) as session:
        progress._sync(session, student_id)
        admin = start(database, _delete(bank_id))
        [query] = wait_until_blocked(database)
        assert "FROM problem" in query
        assert "FOR UPDATE" in query
        session.commit()
    admin.result()

    with Session(database) as session:
        progress.sync_progress(session, student_id)
    assert _solves(database, student_id) == {copy_id: (as_utc(NOON), True)}
    assert _days(database, student_id) == {TODAY: ("solved", False)}


@pytest.mark.parametrize("caller", [
    "worker",
    # TODO: bỏ xfail khi sync_progress chịu được việc bài gốc bị xoá giữa lúc đọc và lúc ghi
    pytest.param("page", marks=pytest.mark.xfail(
        raises=IntegrityError, strict=True, reason="sync_progress để lỗi khoá ngoại thành 500")),
])
def test_recording_copy_solve_while_bank_problem_is_deleted(
    database, student_id, bank_with_copy, caller
):
    """Bản sao vừa giải xong, chưa ghi tiến độ, đúng lúc Admin xoá bài gốc mà chưa commit."""
    bank_id, copy_id = bank_with_copy
    submission_id = _accept_new(database, student_id, NOON, copy_id)
    record = {
        "worker": lambda session: progress.record_accepted(submission_id, session.get_bind()),
        "page": lambda session: progress.sync_progress(session, student_id),
    }[caller]

    with pause_after(database, "DELETE FROM problem WHERE") as deleting:
        admin = start(database, _delete(bank_id))
        deleting.wait_reached()
        recording = start(database, record)
        [query] = wait_until_blocked(database)
        assert query.startswith("INSERT INTO problem_solve")
        deleting.resume()
        admin.result()
    recording.result()

    with Session(database) as session:
        progress.sync_progress(session, student_id)
    assert _solves(database, student_id) == {copy_id: (as_utc(NOON), True)}
    assert _days(database, student_id) == {TODAY: ("solved", False)}
