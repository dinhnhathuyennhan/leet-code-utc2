"""Làm bài và nộp bài ở khu luyện tập.

``submit``, ``regrade`` và ``rejudge_failed`` tự commit rồi tự đưa bài vào hàng đợi luyện tập;
router không enqueue.
"""

from sqlmodel import Session

from app.models import Submission, User
from app.modules.practice.schemas import (
    PracticeProblemResponse,
    PracticeSubmissionDetailResponse,
    PracticeSubmissionListResponse,
    RejudgeResponse,
)
from app.modules.submissions.judge0.schemas import CodeRequest, RunResponse


def get_problem(
    session: Session, problem_id: int, current_user: User
) -> PracticeProblemResponse:
    raise NotImplementedError


def run(
    session: Session, problem_id: int, data: CodeRequest, current_user: User
) -> RunResponse:
    raise NotImplementedError


def submit(
    session: Session, problem_id: int, data: CodeRequest, current_user: User
) -> Submission:
    raise NotImplementedError


def list_submissions(
    session: Session,
    current_user: User,
    *,
    problem_id: int | None,
    page: int,
    page_size: int,
) -> PracticeSubmissionListResponse:
    raise NotImplementedError


def get_submission(
    session: Session, submission_id: int, current_user: User
) -> PracticeSubmissionDetailResponse:
    raise NotImplementedError


def regrade(session: Session, submission_id: int, current_user: User) -> Submission:
    """Sinh viên chấm lại bài của chính mình khi trạng thái là ``internal_error``."""
    raise NotImplementedError


def rejudge_failed(session: Session, problem_id: int) -> RejudgeResponse:
    """Admin chấm lại các bài nộp luyện tập chưa đạt của một bài."""
    raise NotImplementedError
