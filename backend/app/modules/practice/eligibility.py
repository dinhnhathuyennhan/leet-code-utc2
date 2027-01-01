"""Nơi duy nhất định nghĩa "bài ngân hàng dùng được để luyện".

Chỉ import model, để mọi module (kể cả máy chấm) dùng được mà không bị import vòng.
"""

from sqlmodel import col, select

from app.models import Problem, Testcase
from app.modules.problems.bank import BANK_PROBLEM_FILTER


def eligible_problem_filters() -> tuple:
    """Điều kiện ``where`` trên ``Problem``: bài ngân hàng, bật luyện tập, có dòng testcase thật.

    Không dựa vào ``total_number_testcase`` vì đó chỉ là con số đếm sẵn.
    """
    return (
        *BANK_PROBLEM_FILTER,
        col(Problem.practice_enabled).is_(True),
        select(Testcase.testcase_id)
        .where(col(Testcase.problem_id) == col(Problem.problem_id))
        .correlate(Problem)  # truy vấn ngoài có thể cũng join Testcase
        .exists(),
    )
