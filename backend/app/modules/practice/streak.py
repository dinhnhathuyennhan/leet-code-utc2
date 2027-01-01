"""Lửa cá nhân: chuỗi, kỷ lục, lượt đóng băng và lịch 30 ngày.

Các số này không lưu mà tính lại từ danh sách ngày trong ``streak_day``
(docs/proposals/practice-roadmap.md, mục 4). ``progress`` không được import module này.
"""

from collections.abc import Set
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlmodel import Session

from app.modules.practice.schemas import CalendarDay, StreakResponse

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
    """Tính chuỗi từ các ngày có lửa ``lit`` và các ngày đang chờ ``pending``."""
    # TODO: Task 2 tính chuỗi thật
    return StreakState(
        current=0, longest=0, freezes_left=FREEZES_PER_MONTH, frozen=frozenset()
    )


def waiting_days(session: Session, student_id: UUID, now: datetime) -> WaitingDays:
    """Các ngày trung tính vì bài nộp chưa có kết quả."""
    # TODO: Task 2 đọc bài nộp đang chờ
    return WaitingDays(days=frozenset(), reason=None)


def get_streak(
    session: Session, student_id: UUID, today: date, waiting: WaitingDays
) -> StreakResponse:
    """Trạng thái lửa của sinh viên tính tới ``today``; chỉ đọc."""
    # TODO: Task 2 đọc streak_day và dựng lịch thật
    return StreakResponse(
        current=0,
        longest=0,
        freezes_left=FREEZES_PER_MONTH,
        freezes_per_month=FREEZES_PER_MONTH,
        lit_today=False,
        calendar=[
            CalendarDay(day=today - timedelta(days=offset), status="none")
            for offset in range(_CALENDAR_DAYS - 1, -1, -1)
        ],
        waiting=waiting.reason,
    )
