"""Giao bài hôm nay trên PostgreSQL thật: hai tab, Admin sửa bài giữa chừng, nộp bài cùng lúc.

SQLite bỏ qua ``FOR UPDATE``/``FOR KEY SHARE`` và test ở đó không bật khoá ngoại, nên các ca này
chỉ kiểm tra được ở job PostgreSQL của CI. Cách ép thứ tự: xem ``concurrency.py``.
"""

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, delete
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.core.utils.datetime_utils import VN_TZ
from app.models import DailyProblem, Problem, RoadmapStage, StreakDay, Submission, User
from app.models import Testcase as CaseRow
from app.modules.practice import daily_service, progress, submission_service
from app.modules.practice.schemas import TodayResponse
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import ProblemUpdateRequest
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.integration.postgres.concurrency import (
    Task,
    pause_after,
    private_database,
    start,
    wait_until_blocked,
)
from tests.support.fixtures.builders import (
    make_daily_problem,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_streak_day,
    make_submission,
    make_testcase,
    make_user,
)

TODAY = date(2026, 3, 15)
NOON = datetime(2026, 3, 15, 12, tzinfo=VN_TZ)
CODE = CodeRequest(language="python", code="def two_sum(nums, target):\n    return [0, 1]\n")


@pytest.fixture()
def database() -> Iterator[Engine]:
    with private_database("practice_today") as engine:
        yield engine


@pytest.fixture(autouse=True)
def _fixed_now(monkeypatch):
    for module in (daily_service, progress, submission_service, judge_service):
        monkeypatch.setattr(module, "now_utc", lambda: NOON.astimezone(UTC))


@pytest.fixture()
def student_id(database: Engine) -> uuid.UUID:
    with Session(database) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        session.commit()
        return student.user_id


def _bank(database: Engine, count: int) -> list[int]:
    """Các bài ngân hàng dùng được, ngoài mọi chặng; bài đầu được giao trước."""
    with Session(database) as session:
        problems = [make_problem(session, title=f"P{index}", total_number_testcase=1)
                    for index in range(count)]
        for problem in problems:
            make_testcase(session, problem)
        session.commit()
        return [problem.problem_id for problem in problems]


def _get_today(session: Session, student_id: uuid.UUID) -> TodayResponse:
    return daily_service.get_today(session, session.get(User, student_id))


def _open_page(database: Engine, student_id: uuid.UUID) -> Task:
    return start(database, lambda session: _get_today(session, student_id))


def _today(database: Engine, student_id: uuid.UUID) -> TodayResponse:
    with Session(database) as session:
        return _get_today(session, student_id)


def _rows(database: Engine) -> list[tuple[uuid.UUID, date, int]]:
    with Session(database) as session:
        return [
            (row.student_id, row.day, row.problem_id)
            for row in session.exec(select(DailyProblem)).all()
        ]


def _delete(session: Session, problem_id: int) -> None:
    problem_service.delete_bank_problem(session, problem_id)


def _disable(session: Session, problem_id: int) -> None:
    problem_service.update_bank_problem(
        session, problem_id, ProblemUpdateRequest(practice_enabled=False))


def _delete_testcases(session: Session, problem_id: int) -> None:
    """API không cho xoá testcase cuối; dùng đúng khoá của API rồi xoá hết."""
    problem_service._get_bank_problem_for_update(session, problem_id)
    session.exec(delete(CaseRow).where(CaseRow.problem_id == problem_id))
    session.commit()


# ─── Hai tab ──────────────────────────────────────────────────────────────────


def test_two_tabs_opening_first_time_get_the_same_problem(database, student_id):
    """Cả hai tab đều thấy chưa có bài rồi cùng chờ khoá."""
    _bank(database, 2)
    with Session(database) as blocker:
        blocker.get(User, student_id, with_for_update={"key_share": True})
        tabs = [_open_page(database, student_id) for _ in range(2)]
        for query in wait_until_blocked(database, 2):
            assert 'FROM "user"' in query
        blocker.rollback()
    first, second = (tab.result() for tab in tabs)

    assert first.problem is not None
    assert first == second
    assert _rows(database) == [(student_id, TODAY, first.problem.problem_id)]


def test_second_tab_keeps_first_tabs_choice_when_a_better_problem_appears(database, student_id):
    """Tab 1 đã chọn bài nhưng chưa commit thì chặng vừa mở có bài ưu tiên hơn: tab 2 không đổi."""
    [assigned] = _bank(database, 1)
    with Session(database) as session:
        make_stage(session, 1)
        session.commit()

    with pause_after(database, "INSERT INTO daily_problem") as assigning:
        first = _open_page(database, student_id)
        assigning.wait_reached()
        with Session(database) as admin:
            better = make_problem(admin, title="Better")
            make_testcase(admin, better)
            make_stage_item(admin, admin.exec(select(RoadmapStage)).one(), better, "practice")
            admin.commit()
        second = _open_page(database, student_id)
        [query] = wait_until_blocked(database)
        assert 'FROM "user"' in query
        assigning.resume()

        assert first.result().problem.problem_id == assigned
        assert second.result().problem.problem_id == assigned
    assert _rows(database) == [(student_id, TODAY, assigned)]


# ─── Admin sửa hoặc xoá bài ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("edit", "paused_sql"),
    [
        (_delete, "DELETE FROM problem WHERE"),
        (_disable, "UPDATE problem SET"),
        (_delete_testcases, "DELETE FROM testcase"),
    ],
    ids=["delete", "disable", "delete-testcases"],
)
def test_problem_becoming_unusable_while_being_chosen(database, student_id, edit, paused_sql):
    """Admin chưa commit nên bài vẫn được chọn; request phải chờ rồi chọn bài khác."""
    chosen, other = _bank(database, 2)
    with pause_after(database, paused_sql) as editing:
        admin = start(database, lambda session: edit(session, chosen))
        editing.wait_reached()
        page = _open_page(database, student_id)
        [query] = wait_until_blocked(database)
        assert "FROM problem" in query
        assert "FOR KEY SHARE" in query
        editing.resume()
        admin.result()

    assert page.result().problem.problem_id == other
    assert _rows(database) == [(student_id, TODAY, other)]


def test_deleting_a_problem_waits_until_it_is_assigned(database, student_id):
    """Request khoá bài trước: Admin chờ, rồi dòng vừa giao mất theo bài (CASCADE)."""
    chosen, other = _bank(database, 2)
    with pause_after(database, "INSERT INTO daily_problem") as assigning:
        page = _open_page(database, student_id)
        assigning.wait_reached()
        admin = start(database, lambda session: _delete(session, chosen))
        [query] = wait_until_blocked(database)
        assert "FROM problem" in query
        assert "FOR UPDATE" in query
        assigning.resume()
        assert page.result().problem.problem_id == chosen
        admin.result()

    assert _rows(database) == []
    assert _today(database, student_id).problem.problem_id == other


@pytest.fixture()
def disabled_daily(database: Engine, student_id: uuid.UUID) -> tuple[int, int]:
    """Bài hôm nay vừa bị tắt nên phải thay; trả về (bài đang giao, bài sẽ thay)."""
    current, other = _bank(database, 2)
    with Session(database) as session:
        problem = session.get(Problem, current)
        problem.practice_enabled = False
        make_daily_problem(session, session.get(User, student_id), problem, TODAY)
        session.commit()
    return current, other


def test_replacing_a_row_that_is_being_deleted_with_its_problem(
    database, student_id, disabled_daily
):
    """CASCADE đã xoá dòng nhưng chưa commit: ``ON CONFLICT`` chờ rồi thêm dòng mới."""
    current, other = disabled_daily
    with pause_after(database, "DELETE FROM problem WHERE") as deleting:
        admin = start(database, lambda session: _delete(session, current))
        deleting.wait_reached()
        page = _open_page(database, student_id)
        [query] = wait_until_blocked(database)
        assert query.startswith("INSERT INTO daily_problem")
        deleting.resume()
        admin.result()

    assert page.result().problem.problem_id == other
    assert _rows(database) == [(student_id, TODAY, other)]


def test_deleting_a_problem_while_its_row_is_being_replaced(database, student_id, disabled_daily):
    """Chiều ngược lại: dòng đã đổi sang bài khác thì CASCADE không được xoá nó."""
    current, other = disabled_daily
    with pause_after(database, "INSERT INTO daily_problem") as replacing:
        page = _open_page(database, student_id)
        replacing.wait_reached()
        admin = start(database, lambda session: _delete(session, current))
        [query] = wait_until_blocked(database)
        assert "DELETE FROM" in query
        replacing.resume()
        assert page.result().problem.problem_id == other
        admin.result()

    assert _rows(database) == [(student_id, TODAY, other)]
    with Session(database) as session:
        assert session.get(Problem, current) is None


def test_deleted_daily_problem_is_replaced_and_streak_is_kept(database, student_id):
    """CASCADE thật: chỉ mất dòng của bài bị xoá, của mọi sinh viên; ngày có lửa còn nguyên."""
    first, second = _bank(database, 2)
    yesterday = TODAY - timedelta(days=1)
    with Session(database) as session:
        student = session.get(User, student_id)
        other = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        make_daily_problem(session, other, session.get(Problem, first), TODAY)
        make_daily_problem(session, student, session.get(Problem, second), yesterday)
        make_streak_day(session, student, yesterday)
        session.commit()
    assert _today(database, student_id).problem.problem_id == first

    with Session(database) as session:
        _delete(session, first)

    assert _rows(database) == [(student_id, yesterday, second)]
    body = _today(database, student_id)
    assert body.problem.problem_id == second
    assert body.streak.current == 1
    with Session(database) as session:
        assert session.exec(select(StreakDay.day)).all() == [yesterday]


# ─── Cùng lúc với nộp bài và ghi tiến độ ──────────────────────────────────────


@pytest.mark.parametrize("first_in", ["page", "submit"])
def test_page_submit_and_worker_of_one_student(
    database, student_id, monkeypatch, caplog, first_in
):
    """Ai vào trước thì giữ khoá ``user``; hai bên còn lại xếp hàng, không deadlock."""
    monkeypatch.setattr(grading_queue, "enqueue", lambda *args, **kwargs: None)
    graded_id, yesterdays, _spare = _bank(database, 3)
    with Session(database) as session:
        student = session.get(User, student_id)
        # Bài giao hôm qua: nộp được mà không cần bù tiến độ trước
        make_daily_problem(
            session, student, session.get(Problem, yesterdays), TODAY - timedelta(days=1))
        session.commit()

    def submit(session: Session) -> int:
        return submission_service.submit(
            session, yesterdays, CODE, session.get(User, student_id)).submission_id

    def accept() -> int:
        with Session(database) as session:
            submission = make_submission(
                session, session.get(Problem, graded_id), session.get(User, student_id),
                status="accepted", submitted_datetime=NOON,
            )
            session.commit()
            return submission.submission_id

    paused_sql = {"page": "INSERT INTO daily_problem", "submit": "INSERT INTO submission"}[first_in]
    with pause_after(database, paused_sql) as pause:
        if first_in == "page":
            page = _open_page(database, student_id)
            pause.wait_reached()
            submitting = start(database, submit)
        else:
            submitting = start(database, submit)
            pause.wait_reached()
            page = _open_page(database, student_id)
        wait_until_blocked(database)
        accepted_id = accept()
        worker = Task(lambda: progress.record_accepted(accepted_id, database))
        for query in wait_until_blocked(database, 2):
            assert 'FROM "user"' in query
        pause.resume()
        body, submission_id = page.result(), submitting.result()
        worker.result()

    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
    with Session(database) as session:
        assert session.get(Submission, submission_id).status == "pending"
        assert session.exec(select(StreakDay.day, StreakDay.kind)).all() == [(TODAY, "solved")]
    assert body.problem is not None
    assert len(_rows(database)) == 2


# ─── Bài ôn ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("open_page_first", [True, False])
def test_review_done_and_lit_today_agree(database, student_id, open_page_first):
    """Làm lại trước hay sau khi mở trang: bài ôn xong thì hôm nay có lửa ngay ở lần gọi đó."""
    [problem_id] = _bank(database, 1)
    with Session(database) as session:
        make_solve(
            session, session.get(User, student_id), session.get(Problem, problem_id),
            NOON - timedelta(days=40),
        ).counts_for_streak = False
        session.commit()
    if open_page_first:
        before = _today(database, student_id)
        assert (before.problem.source, before.problem.done) == ("review", False)
        assert before.streak.lit_today is False

    with Session(database) as session:
        submission_id = make_submission(
            session, session.get(Problem, problem_id), session.get(User, student_id),
            status="accepted", submitted_datetime=NOON,
        ).submission_id
        session.commit()
    progress.record_accepted(submission_id, database)
    after = _today(database, student_id)

    assert (after.problem.source, after.problem.done) == ("review", True)
    assert (after.streak.lit_today, after.streak.current) == (True, 1)
    with Session(database) as session:
        assert session.exec(select(StreakDay.day, StreakDay.kind)).all() == [(TODAY, "review")]
