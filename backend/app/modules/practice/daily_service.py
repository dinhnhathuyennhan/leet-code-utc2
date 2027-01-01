"""Bài hôm nay (docs/proposals/practice-roadmap.md, mục 5)."""

from datetime import date
from uuid import UUID

from sqlmodel import Session

from app.core.utils.datetime_utils import VN_TZ, now_utc
from app.models import User
from app.modules.practice import streak
from app.modules.practice.schemas import TodayResponse


def get_today(session: Session, current_user: User) -> TodayResponse:
    """Bài hôm nay và trạng thái lửa theo ngày giờ Việt Nam."""
    now = now_utc()  # lấy đúng một lần cho cả request
    today = now.astimezone(VN_TZ).date()
    # TODO: Task 3 bù tiến độ rồi lấy hoặc chọn bài
    waiting = streak.waiting_days(session, current_user.user_id, now)
    return TodayResponse(
        date=today,
        problem=None,
        streak=streak.get_streak(session, current_user.user_id, today, waiting),
    )


def is_daily_problem(session: Session, problem_id: int, student_id: UUID, today: date) -> bool:
    """``problem_id`` có phải bài được giao cho sinh viên (để được quyền mở bài)."""
    # TODO: Task 3 đọc daily_problem
    return False
