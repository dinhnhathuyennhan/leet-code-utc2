import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from sqlmodel import Session, select

from app.core import config
from app.core.database import engine
from app.models import Problem, Submission

logger = logging.getLogger(__name__)

# Bài trên lớp và bài luyện tập chấm ở hai nhóm worker riêng, để lúc đông người luyện tập
# không làm chậm bài nộp sát hạn trên lớp (và ngược lại).
_executor: ThreadPoolExecutor | None = None
_practice_executor: ThreadPoolExecutor | None = None
_lock = threading.Lock()
STARTUP_QUERY_TIMEOUT_SECONDS = float(os.getenv("GRADING_STARTUP_TIMEOUT_SECONDS", "10"))


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(
                max_workers=config.GRADING_WORKERS, thread_name_prefix="grading"
            )
        return _executor


def _get_practice_executor() -> ThreadPoolExecutor:
    global _practice_executor
    with _lock:
        if _practice_executor is None:
            _practice_executor = ThreadPoolExecutor(
                max_workers=config.PRACTICE_GRADING_WORKERS, thread_name_prefix="grading-practice"
            )
        return _practice_executor


def _grade(submission_id: int, practice: bool = False) -> None:
    from app.modules.submissions.judge0.service import grade_submission  # tránh import vòng

    try:
        if practice:
            grade_submission(submission_id, practice=True)
        else:
            grade_submission(submission_id)
    except Exception:
        logger.exception("Chấm bài thất bại ngoài dự kiến, submission_id=%s", submission_id)


def enqueue(submission_id: int, delay_seconds: float = 0, *, practice: bool = False) -> None:
    """Đưa bài vào hàng đợi chấm; ``practice`` chọn hàng đợi của khu luyện tập."""
    if delay_seconds > 0:
        timer = threading.Timer(
            delay_seconds, _enqueue_after_delay, args=(submission_id, practice)
        )
        timer.daemon = True
        timer.start()
        return
    if practice:
        _get_practice_executor().submit(_grade, submission_id, True)
    else:
        _get_executor().submit(_grade, submission_id)


def _enqueue_after_delay(submission_id: int, practice: bool) -> None:
    """Chạy trong thread của Timer khi hết giờ hẹn.

    Backend có thể đã gọi ``stop()`` trong lúc chờ, khi đó executor từ chối việc mới. Bài vẫn
    là pending/processing trong DB nên ``start()`` lần sau sẽ đưa lại vào hàng đợi.
    """
    try:
        enqueue(submission_id, practice=practice)
    except RuntimeError:
        logger.warning(
            "Không đưa được bài nộp vào hàng đợi chấm (backend đang dừng?), submission_id=%s",
            submission_id,
            exc_info=True,
        )


def start() -> None:
    """Gọi lúc backend khởi động: chấm lại các bài đang dở dang do backend từng dừng."""
    # Tạo sẵn cả hai: Timer hẹn từ trước mà nổ sau stop() phải gặp executor đã đóng, không
    # được tạo executor mới giữa lúc backend đang dừng.
    _get_executor()
    _get_practice_executor()
    started_at = time.monotonic()
    logger.info("Grading queue startup: checking for pending submissions")
    try:
        with Session(engine) as session:
            unfinished = session.exec(
                select(Submission.submission_id, Problem.lesson_id, Problem.exam_id)
                .join(Problem, Submission.problem_id == Problem.problem_id)
                .where(Submission.status.in_(("pending", "processing")))
            ).all()
        elapsed = time.monotonic() - started_at
        if elapsed > STARTUP_QUERY_TIMEOUT_SECONDS:
            logger.warning(
                "Grading queue startup query took %.2fs (target <= %.2fs)",
                elapsed,
                STARTUP_QUERY_TIMEOUT_SECONDS,
            )
    except Exception:
        logger.exception("Could not load pending submissions for grading queue recovery")
        return
    for submission_id, lesson_id, exam_id in unfinished:
        # Bài ngân hàng: bài nộp ở khu luyện tập. Bài thi chấm cùng hàng đợi với bài trên lớp
        if lesson_id is None and exam_id is None:
            enqueue(submission_id, practice=True)
        else:
            enqueue(submission_id)
    if unfinished:
        logger.info("Đã đưa %d bài nộp dở dang vào hàng đợi chấm", len(unfinished))
    logger.info(
        "Grading queue startup complete in %.2fs; recovered %d submissions",
        time.monotonic() - started_at,
        len(unfinished),
    )


def stop() -> None:
    for executor in (_executor, _practice_executor):
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
