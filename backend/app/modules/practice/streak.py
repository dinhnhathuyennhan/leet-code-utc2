"""Lửa cá nhân: chuỗi, kỷ lục, lượt đóng băng và lịch 30 ngày.

Các số này không lưu mà tính lại từ danh sách ngày trong ``streak_day``
(docs/proposals/practice-roadmap.md, mục 4). ``progress`` không được import module này.
"""

from collections import Counter
from collections.abc import Set
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, func
from sqlmodel import Session, col, select

from app.core.utils.datetime_utils import vn_day_start
from app.models import DailyProblem, Problem, ProblemSolve, StreakDay, Submission
from app.modules.practice import progress
from app.modules.practice.schemas import CalendarDay, StreakResponse
from app.modules.submissions.judge0.service import ACTIVE_STATUSES

FREEZES_PER_MONTH = 2
_CALENDAR_DAYS = 30


@dataclass(frozen=True)
class StreakState:
    current: int
    longest: int
    freezes_left: int  # của tháng chứa hôm nay
    frozen: frozenset[date]


@dataclass(frozen=True)
class WaitingDays:
    """Những ngày còn bài nộp đang chờ kết quả, và lý do để giao diện báo."""

    days: frozenset[date]
    reason: Literal["grading", "failed"] | None


def compute_streak(lit: Set[date], pending: Set[date], today: date) -> StreakState:
    """Tính chuỗi từ các ngày có lửa ``lit`` và các ngày đang chờ ``pending``.

    Ngày lỡ dùng một lượt đóng băng của tháng chứa ngày đó, hết lượt thì chuỗi về 0. Ngày đang
    chờ và hôm nay chưa có lửa thì bỏ qua. Ngày sau ``today`` không được tính.
    """
    current = longest = 0
    frozen: set[date] = set()
    used: Counter[tuple[int, int]] = Counter()  # lượt đã dùng theo (năm, tháng)
    day = min(lit, default=today)
    while day <= today:
        if day in lit:
            current += 1
            longest = max(longest, current)
        elif current and day != today and day not in pending:
            month = (day.year, day.month)
            if used[month] < FREEZES_PER_MONTH:
                used[month] += 1
                frozen.add(day)
            else:
                current = 0
        day += timedelta(days=1)
    return StreakState(
        current=current,
        longest=longest,
        freezes_left=FREEZES_PER_MONTH - used[(today.year, today.month)],
        frozen=frozenset(frozen),
    )


def _best_streak(
    on_time: Set[date], late: Set[date], pending: Set[date], today: date
) -> StreakState:
    """Chuỗi có lợi nhất cho sinh viên khi lần lượt bỏ qua 0, 1, 2... ngày cộng muộn cũ nhất.

    Ngày cộng muộn có thể nối dài chuỗi, nhưng cũng có thể nằm trước chuỗi hiện tại và ăn hết
    lượt đóng băng của tháng. Chọn chuỗi dài nhất, rồi còn nhiều lượt nhất, rồi giữ nhiều ngày
    nhất. Kỷ lục là số lớn nhất của mọi cách.
    """
    newest_first = sorted(late, reverse=True)
    states = [
        compute_streak(on_time | set(newest_first[:kept]), pending, today)
        for kept in range(len(newest_first), -1, -1)
    ]
    # max() trả về phần tử đầu tiên khi bằng nhau, tức là bản giữ nhiều ngày hơn
    best = max(states, key=lambda state: (state.current, state.freezes_left))
    return replace(best, longest=max(state.longest for state in states))


def waiting_days(session: Session, student_id: UUID, now: datetime) -> WaitingDays:
    """Hôm nay và hôm qua, nếu còn bài nộp chưa có kết quả mà nếu đúng thì sẽ cho lửa.

    Gọi **trước** ``sync_progress``: đọc sau thì bài vừa chấm xong có thể lọt khe, lửa tắt trong
    chốc lát. Không xét ``PENDING_TTL`` vì bài quá hạn chờ vẫn được chấm.
    """
    today = progress.vn_date(now)
    rows = session.exec(
        select(
            Submission.status, Submission.submitted_datetime,
            ProblemSolve.first_solved_at, ProblemSolve.counts_for_streak, DailyProblem.day,
        )
        .join(Problem, col(Problem.problem_id) == col(Submission.problem_id))
        .outerjoin(ProblemSolve, and_(
            col(ProblemSolve.student_id) == col(Submission.student_id),
            col(ProblemSolve.problem_id)
            == func.coalesce(Problem.source_problem_id, Problem.problem_id),
        ))
        # Bài ôn phải nộp ở khu luyện tập nên khớp đúng id bài, không quy bản sao về bài nguồn
        .outerjoin(DailyProblem, and_(
            col(DailyProblem.student_id) == col(Submission.student_id),
            col(DailyProblem.problem_id) == col(Submission.problem_id),
            col(DailyProblem.source) == "review",
        ))
        .where(
            Submission.student_id == student_id,
            col(Submission.status).in_((*ACTIVE_STATUSES, "internal_error")),
            col(Submission.submitted_datetime) >= vn_day_start(today - timedelta(days=1)),
            col(Submission.submitted_datetime) < vn_day_start(today + timedelta(days=1)),
        )
    )
    days: set[date] = set()
    grading = False
    for status, submitted_at, first_solved_at, counts_for_streak, assigned in rows:
        submitted = progress.vn_date(submitted_at)
        would_light = (
            first_solved_at is None
            or (counts_for_streak and submitted_at < first_solved_at)
            or (assigned is not None and progress.is_review_on_time(assigned, submitted))
        )
        if would_light:
            days.add(submitted)
            grading = grading or status != "internal_error"
    if not days:
        return WaitingDays(days=frozenset(), reason=None)
    return WaitingDays(days=frozenset(days), reason="grading" if grading else "failed")


def get_streak(
    session: Session, student_id: UUID, today: date, waiting: WaitingDays
) -> StreakResponse:
    """Trạng thái lửa của sinh viên tính tới ``today``; chỉ đọc.

    Lịch và ``lit_today`` luôn hiện mọi ngày có lửa, kể cả ngày bị bỏ qua khi tính chuỗi.
    """
    late_by_day = dict(session.exec(
        select(StreakDay.day, StreakDay.late)
        .where(StreakDay.student_id == student_id, col(StreakDay.day) <= today)
    ).all())
    lit = late_by_day.keys()
    late_days = {day for day, late in late_by_day.items() if late}
    state = _best_streak(lit - late_days, late_days, waiting.days, today)

    def status(day: date) -> Literal["lit", "pending", "frozen", "none"]:
        if day in lit:
            return "lit"
        if day in waiting.days:
            return "pending"
        return "frozen" if day in state.frozen else "none"

    return StreakResponse(
        current=state.current,
        longest=state.longest,
        freezes_left=state.freezes_left,
        freezes_per_month=FREEZES_PER_MONTH,
        lit_today=today in lit,
        calendar=[
            CalendarDay(day=day, status=status(day))
            for day in (
                today - timedelta(days=offset) for offset in range(_CALENDAR_DAYS - 1, -1, -1)
            )
        ],
        # Ngày chờ đã có lửa thì kết quả không còn ảnh hưởng tới chuỗi, không cần báo
        waiting=waiting.reason if waiting.days - lit else None,
    )
