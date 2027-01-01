"""Khoá bài ngân hàng với sinh viên đang thi bản sao của nó.

Chỉ import model để module khác (AI review) dùng được mà không bị import vòng.
"""

from uuid import UUID

from sqlmodel import Session, col, select

from app.core.exceptions import ConflictError
from app.models import ExamAttempt, Problem


class ProblemInExamError(ConflictError):
    """Bài đang nằm trong lượt thi chưa nộp của chính sinh viên."""
    error_code = "PROBLEM_IN_EXAM"


def require_not_in_running_exam(session: Session, problem_id: int, student_id: UUID) -> None:
    """409 khi sinh viên đang thi bài chép từ bài này.

    Phòng thi chỉ cho chạy testcase mẫu. Nộp bài gốc ở khu luyện tập sẽ biết trước kết quả trên
    testcase ẩn, còn trang đề và bài nộp cũ thì có gợi ý và lời giải đã làm.
    """
    if session.exec(
        select(ExamAttempt.attempt_id)
        .join(Problem, col(Problem.exam_id) == col(ExamAttempt.exam_id))
        .where(
            ExamAttempt.student_id == student_id,
            ExamAttempt.status == "in_progress",
            Problem.source_problem_id == problem_id,
        )
        .limit(1)
    ).first() is not None:
        raise ProblemInExamError("Bài này nằm trong bài kiểm tra bạn đang làm, hãy quay lại sau khi nộp bài")
