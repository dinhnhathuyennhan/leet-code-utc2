"""Lửa cá nhân: chuỗi, kỷ lục, lượt đóng băng và lịch 30 ngày.

Các số này không lưu mà tính lại từ danh sách ngày trong ``streak_day``
(docs/proposals/practice-roadmap.md, mục 4). ``progress`` không được import module này.
"""

from collections.abc import Set
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, NamedTuple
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


class _Branch(NamedTuple):
    """Kết quả tới một ngày của một cách chọn ngày muộn."""

    current: int
    freezes_left: int
    counted: int  # số ngày có lửa đã tính
    frozen: frozenset[date]

    def by_streak(self) -> tuple[int, int]:
        return self.current, self.counted

    def by_counted(self) -> int:
        return self.counted


def compute_streak(
    lit: Set[date], pending: Set[date], today: date, late: Set[date] = frozenset()
) -> StreakState:
    """Tính chuỗi từ các ngày có lửa ``lit`` và các ngày đang chờ ``pending``.

    Ngày lỡ dùng một lượt đóng băng của tháng chứa ngày đó, hết lượt thì chuỗi về 0. Ngày đang
    chờ và hôm nay chưa có lửa thì bỏ qua. Ngày sau ``today`` không được tính.

    Mỗi ngày cộng muộn (``late``, nằm trong ``lit``) được tính hoặc coi như ngày trống, tuỳ cách
    nào lợi hơn: nó có thể nối dài chuỗi, nhưng cũng có thể ăn hết lượt của tháng. Chọn chuỗi
    dài nhất, rồi còn nhiều lượt nhất, rồi tính nhiều ngày nhất; kỷ lục xét trên mọi cách chọn.
    """
    branches = [_Branch(0, FREEZES_PER_MONTH, 0, frozenset())]
    longest = 0
    day = min(lit, default=today)
    while day <= today:
        options = []
        for current, left, counted, frozen in branches:
            if day.day == 1:
                left = FREEZES_PER_MONTH
            if day in lit:
                options.append(_Branch(current + 1, left, counted + 1, frozen))
            if day in lit and day not in late:
                continue
            if current == 0 or day == today or day in pending:
                options.append(_Branch(current, left, counted, frozen))
            elif left:
                options.append(_Branch(current, left - 1, counted, frozen | {day}))
            else:
                options.append(_Branch(0, left, counted, frozen))
        # Những ngày sau chỉ phụ thuộc số lượt còn và chuỗi còn hay đã đứt (đã đứt thì ngày lỡ
        # không tốn lượt). Mỗi trường hợp giữ nhánh có chuỗi dài nhất, và nhánh tính nhiều ngày
        # nhất vì nó thắng khi về sau cả hai cùng đứt.
        best = {}
        for rank in (_Branch.by_streak, _Branch.by_counted):
            for branch in sorted(options, key=rank):
                best[rank, branch.current > 0, branch.freezes_left] = branch
        branches = list(dict.fromkeys(best.values()))
        longest = max(longest, *(branch.current for branch in branches))
        day += timedelta(days=1)
    chosen = max(branches, key=lambda branch: branch[:3])
    return StreakState(chosen.current, longest, chosen.freezes_left, chosen.frozen)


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
    state = compute_streak(lit, waiting.days, today, late_days)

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
