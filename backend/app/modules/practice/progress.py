"""Tiến độ luyện tập: bài đã giải và chặng đã mở/đã qua của sinh viên."""

import logging
from uuid import UUID

from sqlalchemy import Engine
from sqlmodel import Session

logger = logging.getLogger(__name__)


def record_accepted(submission_id: int, bind: Engine) -> None:
    """Ghi nhận bài nộp ``accepted``. Tự mở ``Session(bind)`` và không bao giờ raise.

    TODO: khung tạm, chưa ghi gì. Phần thiếu sẽ được ``sync_progress`` bù lại.
    """
    logger.info("Bài nộp %s đã đạt, chưa ghi nhận tiến độ luyện tập", submission_id)


def sync_progress(session: Session, student_id: UUID) -> None:
    """Bù tiến độ còn thiếu từ dữ liệu gốc rồi tính lại các chặng."""
    raise NotImplementedError


def recompute_stages(session: Session, student_id: UUID) -> None:
    """Tính lại chặng đã mở/đã qua; chạy nhiều lần vẫn ra một kết quả."""
    raise NotImplementedError


def unlocked_stage_ids(session: Session, student_id: UUID) -> set[int]:
    raise NotImplementedError


def solved_problem_ids(session: Session, student_id: UUID) -> set[int]:
    raise NotImplementedError
