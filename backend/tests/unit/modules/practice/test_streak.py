"""Tính chuỗi, lịch 30 ngày và ngày đang chờ kết quả (app/modules/practice/streak.py)."""

import random
from itertools import combinations
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlmodel import Session

from app.core.dependencies import Role
from app.models import User
from app.modules.practice import progress, streak
from app.modules.practice.streak import WaitingDays
from app.modules.submissions.judge0.service import PENDING_TTL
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

NOT_WAITING = WaitingDays(days=frozenset(), reason=None)
# 01:00 ngày 10/01 giờ VN, khi ngày UTC vẫn còn là 09/01
NOW = datetime(2026, 1, 9, 18, 0, tzinfo=UTC)
TODAY = date(2026, 1, 10)
YESTERDAY = date(2026, 1, 9)
SUBMITTED_TODAY = datetime(2026, 1, 9, 17, 0, tzinfo=UTC)  # đúng 00:00:00 ngày 10/01 giờ VN
SUBMITTED_YESTERDAY = SUBMITTED_TODAY - timedelta(seconds=1)  # 23:59:59 ngày 09/01


@pytest.fixture()
def student(session: Session) -> User:
    return make_user(session, "6451000001", Role.STUDENT)


@pytest.fixture()
def lesson(session: Session):
    return make_lesson(session, make_course(session, make_user(session, "GV001", Role.TEACHER), "C1"))


def _days(*values: str) -> frozenset[date]:
    """``"01/02"`` là ngày 01 tháng 02 năm 2026; tháng 12 thuộc năm 2025."""
    parsed = [tuple(int(part) for part in value.split("/")) for value in values]
    return frozenset(date(2025 if month == 12 else 2026, month, day) for day, month in parsed)


def _day(value: str) -> date:
    return next(iter(_days(value)))


# ---------- compute_streak ----------
@pytest.mark.parametrize("lit,pending,today,current,longest,freezes_left,frozen", [
    ([], [], "04/01", 0, 0, 2, []),
    (["01/01", "02/01", "03/01"], [], "04/01", 3, 3, 2, []),
    (["01/01", "03/01"], [], "03/01", 2, 2, 1, ["02/01"]),
    (["01/01"], [], "04/01", 1, 1, 0, ["02/01", "03/01"]),
    (["01/01"], [], "05/01", 0, 1, 0, ["02/01", "03/01"]),
    (["01/01", "05/01"], [], "07/01", 0, 1, 0, ["02/01", "03/01"]),
    (["30/01"], [], "03/02", 1, 1, 0, ["31/01", "01/02", "02/02"]),
    (["30/12", "01/01"], [], "01/01", 2, 2, 2, ["31/12"]),
    (["01/01"], ["02/01"], "03/01", 1, 1, 2, []),
    (["10/01", "11/01", "13/01"], [], "13/01", 3, 3, 1, ["12/01"]),
    (["01/01", "10/01", "11/01", "13/01"], [], "13/01", 1, 2, 0, ["02/01", "03/01"]),
    # Ngoài bảng: vừa chờ vừa có lửa là có lửa; hôm nay đang chờ; ngày sau hôm nay không tính
    (["01/01", "02/01"], ["02/01"], "03/01", 2, 2, 2, []),
    (["01/01"], ["02/01"], "02/01", 1, 1, 2, []),
    (["01/01", "02/01"], [], "01/01", 1, 1, 2, []),
    (["02/01"], [], "01/01", 0, 0, 2, []),
])
def test_compute_streak(lit, pending, today, current, longest, freezes_left, frozen):
    state = streak.compute_streak(_days(*lit), _days(*pending), _day(today))

    assert (state.current, state.longest, state.freezes_left) == (current, longest, freezes_left)
    assert state.frozen == _days(*frozen)


# ---------- get_streak ----------
def _statuses(response) -> dict[date, str]:
    """Các ngày khác ``none`` trong lịch."""
    return {item.day: item.status for item in response.calendar if item.status != "none"}


def test_get_streak_without_any_day(session, student):
    response = streak.get_streak(session, student.user_id, TODAY, NOT_WAITING)

    assert (response.current, response.longest, response.freezes_left) == (0, 0, 2)
    assert (response.freezes_per_month, response.lit_today, response.waiting) == (2, False, None)
    assert [item.day for item in response.calendar] == [
        TODAY - timedelta(days=offset) for offset in range(29, -1, -1)
    ]
    assert _statuses(response) == {}


def test_late_day_does_not_shorten_the_streak(session, student):
    for day in ("20/01", "21/01", "23/01"):
        make_streak_day(session, student, _day(day))
    make_streak_day(session, student, _day("01/01"), late=True)

    response = streak.get_streak(session, student.user_id, _day("25/01"), NOT_WAITING)

    assert (response.current, response.longest, response.freezes_left) == (3, 3, 0)
    # Ngày cộng muộn vẫn là ngày có lửa trên lịch; ngày 02, 03 không bị báo đóng băng
    assert _statuses(response) == {
        _day("01/01"): "lit", _day("20/01"): "lit", _day("21/01"): "lit",
        _day("22/01"): "frozen", _day("23/01"): "lit", _day("24/01"): "frozen",
    }


def test_late_day_joining_two_runs_extends_the_streak(session, student):
    for day in ("05/01", "06/01", "10/01"):
        make_streak_day(session, student, _day(day))
    for day in ("07/01", "08/01"):
        make_streak_day(session, student, _day(day), late=True)

    response = streak.get_streak(session, student.user_id, TODAY, NOT_WAITING)

    assert (response.current, response.longest, response.freezes_left) == (5, 5, 1)


@pytest.mark.parametrize("extra_late", [[], ["01/01"]])
def test_useful_late_day_is_kept_when_an_older_one_hurts(session, student, extra_late):
    """Ngày 01 ăn hết lượt của tháng thì chỉ bỏ ngày 01, không bỏ luôn ngày 22 đang nối chuỗi."""
    for day in ("20/01", "21/01", "23/01"):
        make_streak_day(session, student, _day(day))
    for day in ("22/01", *extra_late):
        make_streak_day(session, student, _day(day), late=True)

    response = streak.get_streak(session, student.user_id, _day("26/01"), NOT_WAITING)

    assert (response.current, response.longest, response.freezes_left) == (4, 4, 0)


def test_late_day_does_not_use_up_freezes(session, student):
    """Chuỗi bằng nhau thì chọn cách còn nhiều lượt hơn."""
    for day in ("09/01", "10/01"):
        make_streak_day(session, student, _day(day))
    make_streak_day(session, student, _day("01/01"), late=True)

    response = streak.get_streak(session, student.user_id, TODAY, NOT_WAITING)

    assert (response.current, response.freezes_left) == (2, 2)
    assert _statuses(response) == {
        _day("01/01"): "lit", _day("09/01"): "lit", _day("10/01"): "lit",
    }


def test_full_tie_keeps_more_days(session, student):
    # Lượt tháng 1 không ảnh hưởng tháng 2 nên hai cách bằng nhau: chọn cách tính ngày 20/01
    make_streak_day(session, student, _day("20/01"), late=True)
    make_streak_day(session, student, _day("10/02"))

    response = streak.get_streak(session, student.user_id, _day("10/02"), NOT_WAITING)

    assert (response.current, response.freezes_left) == (1, 2)
    assert _statuses(response) == {
        _day("20/01"): "lit", _day("21/01"): "frozen", _day("22/01"): "frozen",
        _day("10/02"): "lit",
    }


def test_each_late_day_is_chosen_on_its_own():
    """Bỏ ngày 01/02 mà vẫn giữ 25/01; bỏ cả hai thì 29/01 ăn hết lượt của tháng 2."""
    late = _days("25/01", "01/02")
    lit = late | _days("29/01", "10/02", "12/02", "14/02")

    state = streak.compute_streak(lit, frozenset(), _day("14/02"), late)

    assert (state.current, state.longest, state.freezes_left) == (3, 3, 0)
    assert state.frozen == _days("26/01", "27/01", "11/02", "13/02")


def test_late_choice_matches_brute_force():
    """So với thử mọi tập con ngày muộn, trên dữ liệu ngẫu nhiên vắt qua hai tháng."""
    rng = random.Random(20260101)
    days = [date(2026, 1, 12) + timedelta(days=offset) for offset in range(40)]
    for _ in range(400):
        density = rng.choice((0.1, 0.3, 0.5, 0.7))
        today = rng.choice(days[15:])
        on_time = {day for day in days if rng.random() < density}
        late = set(rng.sample([day for day in days if day not in on_time], 5))
        pending = {day for day in days if rng.random() < 0.1}

        state = streak.compute_streak(on_time | late, pending, today, late)

        past = sorted(day for day in late if day <= today)
        choices = [
            (streak.compute_streak(on_time | set(counted), pending, today), size)
            for size in range(len(past) + 1)
            for counted in combinations(past, size)
        ]
        ranks = [(choice.current, choice.freezes_left, size) for choice, size in choices]
        best = max(ranks)
        case = (sorted(on_time), sorted(late), sorted(pending), today)
        assert (state.current, state.freezes_left) == best[:2], case
        assert state.longest == max(choice.longest for choice, _ in choices), case
        # Hoà cả chuỗi lẫn lượt thì ngày đóng băng lấy theo cách tính nhiều ngày nhất
        assert state.frozen in [
            choice.frozen for (choice, _), rank in zip(choices, ranks, strict=True) if rank == best
        ], case


def test_longest_is_taken_from_every_choice(session, student):
    for day in ("01/01", "02/01", "03/01"):
        make_streak_day(session, student, _day(day), late=True)
    for day in ("20/01", "21/01", "23/01", "25/01"):
        make_streak_day(session, student, _day(day))

    # Tính cả ngày muộn: 04, 05 đóng băng, chuỗi về 0, sau đó 2 -> 0 -> 1 -> 0 -> 1, kỷ lục 3.
    # Bỏ ngày muộn: 20, 21, 23, 25 dùng đúng hai lượt nên chuỗi và kỷ lục là 4.
    response = streak.get_streak(session, student.user_id, _day("25/01"), NOT_WAITING)
    assert (response.current, response.longest) == (4, 4)

    # Sang tháng sau chuỗi đứt với mọi lựa chọn; kỷ lục vẫn là 4
    response = streak.get_streak(session, student.user_id, _day("20/02"), NOT_WAITING)
    assert (response.current, response.longest) == (0, 4)


def test_calendar_priority_and_waiting_day_keeps_the_streak(session, student):
    for day in ("05/01", "07/01", "08/01"):
        make_streak_day(session, student, _day(day))
    waiting = WaitingDays(days=frozenset({_day("08/01"), YESTERDAY}), reason="failed")

    response = streak.get_streak(session, student.user_id, TODAY, waiting)

    assert (response.current, response.freezes_left, response.waiting) == (3, 1, "failed")
    assert _statuses(response) == {
        _day("05/01"): "lit", _day("06/01"): "frozen", _day("07/01"): "lit",
        _day("08/01"): "lit", YESTERDAY: "pending",
    }


def test_waiting_is_cleared_when_the_day_is_already_lit(session, student):
    """Bài vừa chấm xong lúc đang mở trang, hoặc nộp thêm bài khi hôm nay đã có lửa."""
    make_streak_day(session, student, TODAY)

    response = streak.get_streak(
        session, student.user_id, TODAY, WaitingDays(days=frozenset({TODAY}), reason="grading")
    )

    assert (response.lit_today, response.waiting) == (True, None)


def test_get_streak_ignores_other_students_and_only_reads(session, engine, student):
    make_streak_day(session, make_user(session, "6451000002", Role.STUDENT), TODAY)
    session.commit()
    student_id = student.user_id

    with count_queries(engine) as queries:
        response = streak.get_streak(session, student_id, TODAY, NOT_WAITING)

    assert (response.current, response.lit_today) == (0, False)
    assert queries.count == 1


# ---------- waiting_days ----------
def _waiting(session: Session, student: User) -> WaitingDays:
    return streak.waiting_days(session, student.user_id, NOW)


@pytest.mark.parametrize("status,reason", [
    ("pending", "grading"), ("processing", "grading"), ("internal_error", "failed"),
])
@pytest.mark.parametrize("submitted,day", [
    (SUBMITTED_TODAY, TODAY), (SUBMITTED_YESTERDAY, YESTERDAY),
    (SUBMITTED_TODAY - timedelta(days=1), YESTERDAY),
])
def test_unsolved_problem_waits(session, student, status, reason, submitted, day):
    make_submission(session, make_problem(session), student, status=status, submitted_datetime=submitted)

    assert _waiting(session, student) == WaitingDays(days=frozenset({day}), reason=reason)


@pytest.mark.parametrize("status", ["accepted", "wrong_answer", "compile_error", "time_limit_exceeded"])
def test_finished_submission_does_not_wait(session, student, status):
    make_submission(
        session, make_problem(session), student, status=status, submitted_datetime=SUBMITTED_TODAY
    )

    assert _waiting(session, student) == NOT_WAITING


@pytest.mark.parametrize("submitted", [
    SUBMITTED_YESTERDAY - timedelta(days=1),  # 23:59:59 hôm kia
    SUBMITTED_TODAY + timedelta(days=1),  # 00:00:00 ngày mai, nộp sau khi request lấy giờ
])
def test_submission_outside_two_days_does_not_wait(session, student, submitted):
    make_submission(
        session, make_problem(session), student, status="pending", submitted_datetime=submitted
    )

    assert _waiting(session, student) == NOT_WAITING


def test_overdue_submission_still_waits(session, student):
    submitted = NOW - PENDING_TTL - timedelta(hours=3)
    make_submission(
        session, make_problem(session), student,
        status="pending", submitted_datetime=submitted, queued_at=submitted,
    )

    assert _waiting(session, student) == WaitingDays(frozenset({YESTERDAY}), "grading")


def test_grading_wins_over_failed(session, student):
    for status, submitted in (("internal_error", SUBMITTED_TODAY), ("pending", SUBMITTED_YESTERDAY)):
        make_submission(
            session, make_problem(session), student, status=status, submitted_datetime=submitted
        )

    assert _waiting(session, student) == WaitingDays(frozenset({TODAY, YESTERDAY}), "grading")


def test_class_submission_waits_unless_bank_problem_is_solved(session, student, lesson):
    bank = make_problem(session)
    copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
    make_submission(session, copy, student, status="pending", submitted_datetime=SUBMITTED_TODAY)
    assert _waiting(session, student) == WaitingDays(frozenset({TODAY}), "grading")

    make_solve(session, student, bank, at=SUBMITTED_YESTERDAY - timedelta(days=5))

    assert _waiting(session, student) == NOT_WAITING


def test_other_students_do_not_matter(session, student):
    problem = make_problem(session)
    other = make_user(session, "6451000002", Role.STUDENT)
    make_submission(session, problem, other, status="pending", submitted_datetime=SUBMITTED_TODAY)
    assert _waiting(session, student) == NOT_WAITING

    make_solve(session, other, problem, at=SUBMITTED_YESTERDAY - timedelta(days=5))
    make_daily_problem(session, other, problem, TODAY, source="review")
    make_submission(session, problem, student, status="pending", submitted_datetime=SUBMITTED_TODAY)

    assert _waiting(session, student) == WaitingDays(frozenset({TODAY}), "grading")

    # Chính sinh viên này đã giải rồi: bài ôn giao cho người khác không tính cho họ
    make_solve(session, student, problem, at=SUBMITTED_YESTERDAY - timedelta(days=5))
    assert _waiting(session, student) == NOT_WAITING


@pytest.mark.parametrize("counts,solved_after,waits", [
    (True, timedelta(hours=1), True),  # chấm lại bài nộp trước mốc đã ghi: mốc sẽ lùi
    (True, timedelta(0), False),
    (True, -timedelta(hours=1), False),
    (False, timedelta(hours=1), False),
])
def test_regrading_an_older_submission(session, student, counts, solved_after, waits):
    problem = make_problem(session)
    solve = make_solve(session, student, problem, at=SUBMITTED_YESTERDAY + solved_after)
    solve.counts_for_streak = counts
    make_submission(
        session, problem, student, status="pending", submitted_datetime=SUBMITTED_YESTERDAY
    )

    expected = WaitingDays(frozenset({YESTERDAY}), "grading") if waits else NOT_WAITING
    assert _waiting(session, student) == expected


@pytest.mark.parametrize("submitted,submitted_day", [
    (SUBMITTED_TODAY, TODAY), (SUBMITTED_YESTERDAY, YESTERDAY),
])
@pytest.mark.parametrize("assigned_before,waits", [(-1, False), (0, True), (1, True), (2, False)])
def test_review_problem_waits_on_its_day_and_the_next(
    session, student, submitted, submitted_day, assigned_before, waits
):
    problem = make_problem(session)
    make_solve(session, student, problem, at=NOW - timedelta(days=40))
    make_daily_problem(
        session, student, problem, submitted_day - timedelta(days=assigned_before), source="review"
    )
    make_submission(session, problem, student, status="pending", submitted_datetime=submitted)

    expected = WaitingDays(frozenset({submitted_day}), "grading") if waits else NOT_WAITING
    assert _waiting(session, student) == expected


def test_review_needs_review_source_and_practice_submission(session, student, lesson):
    bank, other = make_problem(session), make_problem(session)
    copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
    for problem in (bank, other):
        make_solve(session, student, problem, at=NOW - timedelta(days=40))
    make_daily_problem(session, student, bank, TODAY, source="review")
    make_daily_problem(session, student, other, YESTERDAY, source="bank")
    for problem in (copy, other):
        make_submission(
            session, problem, student, status="pending", submitted_datetime=SUBMITTED_TODAY
        )

    assert _waiting(session, student) == NOT_WAITING


def test_waiting_days_uses_one_query(session, engine, student):
    for _ in range(4):
        make_submission(
            session, make_problem(session), student,
            status="pending", submitted_datetime=SUBMITTED_TODAY,
        )
    session.commit()
    student_id = student.user_id

    with count_queries(engine) as queries:
        streak.waiting_days(session, student_id, NOW)

    assert queries.count == 1


def test_page_opened_before_late_result_does_not_lose_the_streak(session, student, monkeypatch):
    """Nộp 23:59:59 hôm qua, mở trang lúc còn đang chấm, rồi kết quả về."""
    monkeypatch.setattr(progress, "now_utc", lambda: NOW)
    make_streak_day(session, student, YESTERDAY - timedelta(days=1))
    submission = make_submission(
        session, make_problem(session), student,
        status="processing", submitted_datetime=SUBMITTED_YESTERDAY,
    )
    waiting = _waiting(session, student)
    progress.sync_progress(session, student.user_id)
    before = streak.get_streak(session, student.user_id, TODAY, waiting)

    submission.status = "accepted"
    session.commit()
    progress.sync_progress(session, student.user_id)
    # Danh sách chờ đọc trước khi có kết quả: ngày đã có lửa thì không còn là đang chờ
    after = streak.get_streak(session, student.user_id, TODAY, waiting)

    assert (before.current, before.freezes_left, before.waiting) == (1, 2, "grading")
    assert (after.current, after.freezes_left, after.waiting) == (2, 2, None)
    assert after.lit_today is False
