"""Xoá đề cũ (cùng testcase, bài nộp, lượt AI review, dữ liệu luyện tập) trước khi import lại đề theo chữ ký hàm.

Mặc định chỉ CHẠY THỬ: in số dòng sẽ xoá rồi rollback, không đổi gì trong DB. Phải truyền
``--yes`` mới thực sự xoá. Luôn ``pg_dump`` backup trước (docs/problem-data-reset-guide.md).

Phạm vi:
- mặc định: đề cũ chưa có chữ ký (``problem.signature IS NULL``), kể cả bản sao trong buổi học.
  Chỉ còn ý nghĩa trước migration ``c6d7e8f9a0b1`` (sau đó cột là NOT NULL, không còn đề cũ);
- ``--all``: mọi đề, kể cả đề đã có chữ ký.

Bảng ``ai_review_usage``, ``submission``, ``testcase`` có khoá ngoại tới ``problem`` mà không
``ON DELETE CASCADE``, ``roadmap_item`` thì chặn xoá đề (RESTRICT), nên script xoá theo đúng thứ
tự trong một transaction, rồi đếm lại
``lesson.total_number_assignment`` của các buổi học bị ảnh hưởng. Buổi học, lớp, tài khoản
và tag giữ nguyên. Chặng của lộ trình cũng giữ nguyên nhưng mất các bài bị xoá: chặng đang công
bố có thể không còn đủ bài. Bài hôm nay (``daily_problem``) của đề bị xoá cũng xoá theo, còn
ngày có lửa (``streak_day``) được giữ nguyên: sinh viên không mất lửa vì đề bị dọn.

Usage (trong ``backend/``, đọc kết nối DB từ ``.env`` ở gốc repo như backend)::

    python -m tools.clear_problems            # chạy thử, chỉ đếm
    python -m tools.clear_problems --yes      # xoá đề cũ
    python -m tools.clear_problems --all --yes
"""
import argparse
import sys
from dataclasses import dataclass

from sqlalchemy import Text, cast, delete, func, inspect, or_, select, update
from sqlmodel import Session

from app.models import (
    AIReviewUsage,
    DailyProblem,
    Lesson,
    Problem,
    ProblemSolve,
    ProblemTag,
    RoadmapItem,
    Submission,
    Testcase,
)


@dataclass(frozen=True)
class ClearCounts:
    problems: int
    bank_problems: int
    lesson_problems: int
    testcases: int
    submissions: int
    ai_review_usages: int
    problem_tags: int
    roadmap_items: int
    problem_solves: int
    daily_problems: int
    lessons: int


def _target_problem_ids(include_all: bool):
    query = select(Problem.problem_id)
    if include_all:
        return query
    # Cột JSON: đề cũ có thể là SQL NULL (thêm cột bằng migration) hoặc JSON null (ORM ghi None)
    return query.where(or_(Problem.signature.is_(None), cast(Problem.signature, Text) == "null"))


def _count(session: Session, model, column, problem_ids) -> int:
    return session.execute(
        select(func.count()).select_from(model).where(column.in_(problem_ids))
    ).scalar_one()


def _has_table(session: Session, model) -> bool:
    """Script còn chạy trên DB chưa có migration khu luyện tập (đề cũ phải xoá trước khi upgrade)."""
    return inspect(session.connection()).has_table(model.__tablename__)


def _count_practice(session: Session, model, problem_ids) -> int:
    return _count(session, model, model.problem_id, problem_ids) if _has_table(session, model) else 0


def count_targets(session: Session, include_all: bool = False) -> ClearCounts:
    problem_ids = _target_problem_ids(include_all)
    problems = _count(session, Problem, Problem.problem_id, problem_ids)
    bank_problems = session.execute(
        select(func.count()).select_from(Problem)
        .where(Problem.problem_id.in_(problem_ids), Problem.lesson_id.is_(None))
    ).scalar_one()
    lessons = session.execute(
        select(func.count(func.distinct(Problem.lesson_id)))
        .where(Problem.problem_id.in_(problem_ids), Problem.lesson_id.is_not(None))
    ).scalar_one()
    return ClearCounts(
        problems=problems,
        bank_problems=bank_problems,
        lesson_problems=problems - bank_problems,
        testcases=_count(session, Testcase, Testcase.problem_id, problem_ids),
        submissions=_count(session, Submission, Submission.problem_id, problem_ids),
        ai_review_usages=_count(session, AIReviewUsage, AIReviewUsage.problem_id, problem_ids),
        problem_tags=_count(session, ProblemTag, ProblemTag.problem_id, problem_ids),
        roadmap_items=_count_practice(session, RoadmapItem, problem_ids),
        problem_solves=_count_practice(session, ProblemSolve, problem_ids),
        daily_problems=_count_practice(session, DailyProblem, problem_ids),
        lessons=lessons,
    )


def clear_problems(session: Session, include_all: bool = False, apply: bool = False) -> ClearCounts:
    """Xoá đề theo phạm vi; ``apply=False`` thì rollback (chạy thử). Trả số dòng xoá/sẽ xoá."""
    counts = count_targets(session, include_all)
    problem_ids = list(session.execute(_target_problem_ids(include_all)).scalars())
    lesson_ids = list(session.execute(
        select(Problem.lesson_id).distinct()
        .where(Problem.problem_id.in_(problem_ids), Problem.lesson_id.is_not(None))
    ).scalars())
    try:
        # Thứ tự theo khoá ngoại: các bảng trỏ tới problem trước, problem sau cùng
        for model in (RoadmapItem, ProblemSolve, DailyProblem):
            if _has_table(session, model):
                session.execute(delete(model).where(model.problem_id.in_(problem_ids)))
        session.execute(delete(AIReviewUsage).where(AIReviewUsage.problem_id.in_(problem_ids)))
        session.execute(delete(Submission).where(Submission.problem_id.in_(problem_ids)))
        session.execute(delete(Testcase).where(Testcase.problem_id.in_(problem_ids)))
        session.execute(delete(ProblemTag).where(ProblemTag.problem_id.in_(problem_ids)))
        session.execute(delete(Problem).where(Problem.problem_id.in_(problem_ids)))
        remaining = (
            select(func.count()).select_from(Problem)
            .where(Problem.lesson_id == Lesson.lesson_id)
            .scalar_subquery()
        )
        session.execute(
            update(Lesson).where(Lesson.lesson_id.in_(lesson_ids))
            .values(total_number_assignment=remaining)
        )
        if apply:
            session.commit()
        else:
            session.rollback()
    except Exception:
        session.rollback()
        raise
    return counts


def _print_counts(counts: ClearCounts, include_all: bool, applied: bool) -> None:
    scope = "mọi đề" if include_all else "đề cũ chưa có chữ ký (signature NULL)"
    verb = "Đã xoá" if applied else "Sẽ xoá"
    print(f"Phạm vi: {scope}")
    print(f"{verb}:")
    print(f"  - đề:            {counts.problems} ({counts.bank_problems} trong ngân hàng, "
          f"{counts.lesson_problems} trong {counts.lessons} buổi học)")
    print(f"  - testcase:      {counts.testcases}")
    print(f"  - bài nộp:       {counts.submissions}")
    print(f"  - lượt AI review: {counts.ai_review_usages}")
    print(f"  - gắn tag:       {counts.problem_tags}")
    print(f"  - bài trong chặng: {counts.roadmap_items}")
    print(f"  - lượt đã giải:   {counts.problem_solves}")
    print(f"  - bài hôm nay:    {counts.daily_problems}")
    if not applied:
        print("Đây là chạy thử, DB không thay đổi. Backup DB rồi chạy lại với --yes để xoá thật.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Xoá đề cũ trước khi import lại theo chữ ký hàm")
    parser.add_argument("--yes", action="store_true", help="Xoá thật (mặc định chỉ chạy thử)")
    parser.add_argument("--all", action="store_true", help="Xoá mọi đề, kể cả đề đã có chữ ký")
    args = parser.parse_args(argv)

    from app.core.database import engine  # import muộn: chỉ CLI mới cần kết nối DB thật

    with Session(engine) as session:
        counts = clear_problems(session, include_all=args.all, apply=args.yes)
    _print_counts(counts, args.all, args.yes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
