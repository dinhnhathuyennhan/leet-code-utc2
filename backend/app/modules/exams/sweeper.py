"""Luồng nền chốt các lượt thi đã hết giờ mà client không gửi nộp (trình duyệt sập, mất mạng).

Chạy trong lifespan của ``app.main`` cạnh hàng đợi chấm. Các endpoint đọc của sinh viên và
giáo viên cũng tự chốt lượt quá hạn khi gặp, nên sweeper chỉ là lớp dự phòng.
"""

import logging
import threading

from sqlmodel import Session

from app.core.database import engine

logger = logging.getLogger(__name__)

SWEEP_INTERVAL_SECONDS = 30

_stop_event = threading.Event()
_thread: threading.Thread | None = None


def sweep_once() -> int:
    from app.modules.exams.service import expire_overdue_attempts  # tránh import vòng

    with Session(engine) as session:
        return expire_overdue_attempts(session)


def _loop() -> None:
    while not _stop_event.wait(SWEEP_INTERVAL_SECONDS):
        try:
            closed = sweep_once()
            if closed:
                logger.info("Đã tự chốt %d lượt thi hết giờ", closed)
        except Exception:
            logger.exception("Không chốt được các lượt thi hết giờ")


def start() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop_event.clear()
    _thread = threading.Thread(target=_loop, name="exam-sweeper", daemon=True)
    _thread.start()


def stop() -> None:
    _stop_event.set()
