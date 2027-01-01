"""Nơi duy nhất định nghĩa "bài trong ngân hàng đề".

Chỉ import model, để mọi module (kể cả máy chấm) dùng được mà không bị import vòng.
"""

from app.models import Problem


def is_bank_problem(problem: Problem) -> bool:
    """Bài nguồn trong ngân hàng: không thuộc buổi học nào và không thuộc bài kiểm tra nào."""
    return problem.lesson_id is None and problem.exam_id is None


BANK_PROBLEM_FILTER = (Problem.lesson_id.is_(None), Problem.exam_id.is_(None))
