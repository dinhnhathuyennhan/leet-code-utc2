"""Nơi duy nhất định nghĩa "bài ngân hàng dùng được để luyện".

Chỉ import model, để mọi module (kể cả máy chấm) dùng được mà không bị import vòng.
"""

from sqlmodel import col, select

from app.models import Problem, Testcase


def eligible_problem_filters() -> tuple:
    """Điều kiện ``where`` trên ``Problem``: bài ngân hàng, bật luyện tập, có dòng testcase thật.

    Không dựa vào ``total_number_testcase`` vì đó chỉ là con số đếm sẵn.
    """
    return (
        col(Problem.lesson_id).is_(None),
        col(Problem.practice_enabled).is_(True),
        select(Testcase.testcase_id)
        .where(col(Testcase.problem_id) == col(Problem.problem_id))
        .correlate(Problem)  # truy vấn ngoài có thể cũng join Testcase
        .exists(),
    )
