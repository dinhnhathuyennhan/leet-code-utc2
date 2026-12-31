"""Lộ trình luyện tập dành cho sinh viên."""

from sqlmodel import Session

from app.models import User
from app.modules.practice.schemas import RoadmapResponse, StageDetailResponse


def get_roadmap(session: Session, current_user: User) -> RoadmapResponse:
    """Các chặng đang công bố kèm trạng thái và tiến độ của sinh viên."""
    raise NotImplementedError


def get_stage(session: Session, stage_id: int, current_user: User) -> StageDetailResponse:
    """Bài đọc và danh sách bài của một chặng; 403 nếu chặng còn khoá."""
    raise NotImplementedError
