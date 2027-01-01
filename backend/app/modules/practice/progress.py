"""Tiến độ luyện tập: bài đã giải, ngày có lửa và chặng đã mở/đã qua của sinh viên.

Mọi thứ ở đây tính lại được từ bài nộp ``accepted``, bài ôn đã giao và lộ trình đang công bố,
nên lần ghi bị lỗi được ``sync_progress`` bù lại (docs/proposals/practice-roadmap.md, mục 3.3,
4 và 7). Máy chấm import module này, nên không được import ``streak`` ở đây.

**Hai worker cùng ghi cho một sinh viên.** Ở READ COMMITTED, hai transaction ghi bài đúng thứ
4 và thứ 5 không thấy dòng chưa commit của nhau, nên cùng kết luận "chưa đủ bài" và chặng bị
bỏ sót. Vì vậy ai cần ghi phải giữ khoá dòng ``user`` tới khi commit và **đọc lại sau khi có
khoá**: ở mức cô lập này mỗi câu lệnh lấy snapshot mới, nên người vào sau thấy đủ dữ liệu
người trước đã commit. ``ON CONFLICT`` là lớp chặn trùng khoá thứ hai.

Đường không có gì để ghi thì chỉ đọc, không khoá, vì ``sync_progress`` chạy ở mỗi lần mở trang.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import Engine, and_, func, or_, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.utils.datetime_utils import VN_TZ, now_utc
from app.models import (
    DailyProblem,
    Problem,
    ProblemSolve,
    RoadmapItem,
    RoadmapStage,
    StreakDay,
    StudentStage,
    Submission,
    User,
)

logger = logging.getLogger(__name__)

_LOCK_TIMEOUT = "2s"
REQUIRED_SECTIONS = ("practice", "apply")
_COMPLETED_MIN_APPLY = 2
_SKIPPED_MIN_APPLY = 3


@dataclass(frozen=True)
class _StageChange:
    """Dòng ``student_stage`` cần thêm, hoặc cần ghi thêm việc qua chặng."""

    stage_id: int
    passed_via: str | None


def vn_date(at: datetime) -> date:
    """Ngày theo giờ Việt Nam của một thời điểm."""
    return at.astimezone(VN_TZ).date()


def is_review_on_time(assigned: date, submitted: date) -> bool:
    """Bài ôn giao ngày ``assigned`` chỉ cho lửa khi nộp trong ngày đó hoặc ngày hôm sau."""
    return assigned <= submitted <= assigned + timedelta(days=1)


def record_accepted(submission_id: int, bind: Engine) -> None:
    """Ghi nhận bài nộp ``accepted``. Tự mở ``Session(bind)`` và không bao giờ raise.

    Gọi sau khi kết quả chấm đã commit. Lỗi (kể cả chờ khoá quá 2 giây) được log và rollback
    toàn bộ; lần mở trang sau ``sync_progress`` sẽ bù.
    """
    try:
        with Session(bind) as session:
            if bind.dialect.name == "postgresql":
                session.connection().execute(text(f"SET LOCAL lock_timeout = '{_LOCK_TIMEOUT}'"))
            student_id = session.exec(
                select(Submission.student_id).where(
                    Submission.submission_id == submission_id, Submission.status == "accepted"
                )
            ).first()
            if student_id is None:
                logger.info("Bỏ qua tiến độ: bài nộp %s không còn accepted", submission_id)
                return
            _sync(session, student_id)
            session.commit()
    except Exception:
        # Chạy trong worker chấm bài: lỗi tiến độ không được làm hỏng kết quả chấm
        logger.exception("Không ghi được tiến độ luyện tập của bài nộp %s", submission_id)


def sync_progress(session: Session, student_id: UUID) -> None:
    """Bù tiến độ còn thiếu từ bài nộp ``accepted`` rồi tính lại các chặng.

    Số truy vấn cố định; không có gì thay đổi thì chỉ đọc. Luôn commit ``session`` đúng một
    lần, nên nơi gọi không được đang giữ khoá dòng hay thay đổi dở dang.

    Admin xoá bài ngân hàng đúng giữa lúc đọc và lúc ghi thì khoá ngoại chặn ghi. Khi đó rollback
    (nhả khoá, bỏ phần ghi dở) rồi làm lại một lần từ đầu: lần này thấy bản sao đã tách khỏi bài.
    """
    try:
        _sync(session, student_id)
    except IntegrityError:
        session.rollback()
        _sync(session, student_id)
    session.commit()


def recompute_stages(session: Session, student_id: UUID) -> None:
    """Tính lại chặng đã mở/đã qua rồi commit; chạy nhiều lần vẫn ra một kết quả."""
    _recompute(session, student_id)
    session.commit()


def unlocked_stage_ids(session: Session, student_id: UUID) -> set[int]:
    """Các chặng đang công bố đã mở với sinh viên (gồm cả chặng đã qua).

    Chỉ đọc những gì đã ghi: sinh viên chưa từng ``sync_progress`` thì chưa có chặng nào, kể
    cả chặng đầu.
    """
    return set(session.exec(
        select(StudentStage.stage_id)
        .join(RoadmapStage, RoadmapStage.stage_id == StudentStage.stage_id)
        .where(StudentStage.student_id == student_id, RoadmapStage.status == "published")
    ))


def solved_problem_ids(session: Session, student_id: UUID) -> set[int]:
    """Id các bài sinh viên đã giải; giải bản sao trên lớp được tính cho bài nguồn.

    **Có thể gồm bài của lớp**: bài không có ``source_problem_id`` được ghi bằng id của chính
    nó. Nơi hiển thị hoặc đếm bài luyện tập phải tự lọc theo bài ngân hàng.
    """
    return set(session.exec(
        select(ProblemSolve.problem_id).where(ProblemSolve.student_id == student_id)
    ))


def _sync(session: Session, student_id: UUID) -> None:
    """Phần lõi của ``sync_progress``, không commit."""
    if _unrecorded_solves(session, student_id):
        _lock_student(session, student_id)
        _save_solves(session, student_id, _unrecorded_solves(session, student_id))
    if _unrecorded_streak_days(session, student_id):
        _lock_student(session, student_id)
        _save_streak_days(session, student_id, _unrecorded_streak_days(session, student_id))
    _recompute(session, student_id)


def _recompute(session: Session, student_id: UUID) -> None:
    """Phần lõi của ``recompute_stages``, không commit."""
    if _stage_changes(session, student_id):
        _lock_student(session, student_id)
        _save_stages(session, student_id, _stage_changes(session, student_id))


def _lock_student(session: Session, student_id: UUID) -> None:
    """Xếp hàng các lần ghi tiến độ của một sinh viên tới khi transaction kết thúc.

    ``FOR NO KEY UPDATE`` để không chặn việc thêm dòng có khoá ngoại tới ``user`` (vd bài nộp).
    """
    session.exec(
        select(User.user_id).where(User.user_id == student_id).with_for_update(key_share=True)
    ).first()


def _insert(session: Session, model: type):
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    return insert(model)


def _unrecorded_solves(session: Session, student_id: UUID) -> list[tuple[int, datetime]]:
    """(bài, giờ nộp đúng sớm nhất) chưa có trong ``problem_solve`` hoặc sớm hơn mốc đã ghi."""
    solved_id = func.coalesce(Problem.source_problem_id, Problem.problem_id)
    earliest = (
        select(
            solved_id.label("problem_id"),
            func.min(Submission.submitted_datetime).label("solved_at"),
        )
        .join(Problem, Problem.problem_id == Submission.problem_id)
        .where(Submission.student_id == student_id, Submission.status == "accepted")
        .group_by(solved_id)
        .subquery()
    )
    return list(session.exec(
        select(earliest.c.problem_id, earliest.c.solved_at)
        .outerjoin(ProblemSolve, and_(
            ProblemSolve.problem_id == earliest.c.problem_id,
            ProblemSolve.student_id == student_id,
        ))
        .where(or_(
            ProblemSolve.problem_id.is_(None),
            earliest.c.solved_at < ProblemSolve.first_solved_at,
        ))
        .order_by(earliest.c.problem_id)
    ))


def _save_solves(session: Session, student_id: UUID, solves: list[tuple[int, datetime]]) -> None:
    """Thêm bài đã giải; trùng khoá thì giữ mốc sớm hơn và giữ nguyên ``counts_for_streak``."""
    if not solves:  # người giữ khoá trước đã ghi đủ
        return
    stmt = _insert(session, ProblemSolve).values([
        {
            "student_id": student_id, "problem_id": problem_id,
            "first_solved_at": solved_at, "counts_for_streak": True,
        }
        for problem_id, solved_at in solves
    ])
    session.exec(stmt.on_conflict_do_update(
        index_elements=["student_id", "problem_id"],
        set_={"first_solved_at": stmt.excluded.first_solved_at},
        where=stmt.excluded.first_solved_at < ProblemSolve.first_solved_at,
    ))


def _unrecorded_streak_days(session: Session, student_id: UUID) -> dict[date, str]:
    """Ngày có lửa -> ``kind``, gồm ngày chưa ghi và ngày ``review`` cần lên ``solved``.

    Tính theo giờ nộp. Đổi sang ngày ở Python vì SQLite (test) không biết múi giờ.
    """
    days: dict[date, str] = {}
    # Khớp đúng id bài ngân hàng nên bài ôn nộp bằng bản sao trên lớp không lọt vào đây
    for assigned, submitted_at in session.exec(
        select(DailyProblem.day, Submission.submitted_datetime)
        .join(Submission, and_(
            Submission.problem_id == DailyProblem.problem_id,
            Submission.student_id == DailyProblem.student_id,
        ))
        .where(
            DailyProblem.student_id == student_id,
            DailyProblem.source == "review",
            Submission.status == "accepted",
        )
    ):
        submitted = vn_date(submitted_at)
        if is_review_on_time(assigned, submitted):
            days[submitted] = "review"
    for solved_at in session.exec(
        select(ProblemSolve.first_solved_at)
        .where(ProblemSolve.student_id == student_id, ProblemSolve.counts_for_streak.is_(True))
    ):
        days[vn_date(solved_at)] = "solved"
    recorded = dict(session.exec(
        select(StreakDay.day, StreakDay.kind).where(StreakDay.student_id == student_id)
    ).all())
    return {
        day: kind for day, kind in days.items() if recorded.get(day) not in (kind, "solved")
    }


def _save_streak_days(session: Session, student_id: UUID, days: dict[date, str]) -> None:
    """Thêm ngày có lửa; trùng khoá thì chỉ nâng ``review`` lên ``solved``, giữ nguyên ``late``."""
    if not days:  # người giữ khoá trước đã ghi đủ
        return
    yesterday = vn_date(now_utc()) - timedelta(days=1)
    stmt = _insert(session, StreakDay).values([
        {"student_id": student_id, "day": day, "kind": kind, "late": day < yesterday}
        for day, kind in sorted(days.items())
    ])
    session.exec(stmt.on_conflict_do_update(
        index_elements=["student_id", "day"],
        set_={"kind": stmt.excluded.kind},
        where=and_(StreakDay.kind == "review", stmt.excluded.kind == "solved"),
    ))


def _stage_changes(session: Session, student_id: UUID) -> list[_StageChange]:
    """Những chặng cần mở hoặc cần ghi là đã qua, theo dữ liệu hiện có.

    Duyệt một lượt theo thứ tự là đã ổn định: chặng chỉ phụ thuộc bài đã giải và chặng liền
    trước, mà chặng liền trước đã xét xong, nên qua chặng 1 kéo theo chặng 2, 3 ngay trong lượt.
    """
    stages = session.exec(
        select(RoadmapStage.stage_id, StudentStage.stage_id, StudentStage.passed_at)
        .outerjoin(StudentStage, and_(
            StudentStage.stage_id == RoadmapStage.stage_id,
            StudentStage.student_id == student_id,
        ))
        .where(RoadmapStage.status == "published")
        .order_by(RoadmapStage.position, RoadmapStage.stage_id)
    ).all()
    counts = {
        (stage_id, section): (total, solved)
        for stage_id, section, total, solved in session.exec(
            select(
                RoadmapItem.stage_id, RoadmapItem.section,
                func.count(RoadmapItem.item_id), func.count(ProblemSolve.problem_id),
            )
            .outerjoin(ProblemSolve, and_(
                ProblemSolve.problem_id == RoadmapItem.problem_id,
                ProblemSolve.student_id == student_id,
            ))
            .where(RoadmapItem.section.in_(REQUIRED_SECTIONS))
            .group_by(RoadmapItem.stage_id, RoadmapItem.section)
        )
    }

    changes = []
    previous_passed = True  # chặng công bố đầu tiên luôn mở
    for stage_id, opened_stage_id, passed_at in stages:
        opened = opened_stage_id is not None
        passed_via = None
        if passed_at is None and (opened or previous_passed):
            practice_total, practice_solved = counts.get((stage_id, "practice"), (0, 0))
            apply_total, apply_solved = counts.get((stage_id, "apply"), (0, 0))
            passed_via = _pass_via(
                practice_total + apply_total, practice_solved + apply_solved, apply_solved
            )
            if not opened or passed_via:
                changes.append(_StageChange(stage_id, passed_via))
        previous_passed = passed_at is not None or passed_via is not None
    return changes


def _pass_via(required_total: int, required_solved: int, apply_solved: int) -> str | None:
    """Cách qua chặng, ``None`` nếu chưa đạt; đạt cả hai điều kiện thì tính là hoàn thành."""
    # 80% làm tròn lên, tính bằng số nguyên để không lệch vì số thực
    if required_solved >= (4 * required_total + 4) // 5 and apply_solved >= _COMPLETED_MIN_APPLY:
        return "completed"
    if apply_solved >= _SKIPPED_MIN_APPLY:
        return "skipped"
    return None


def _save_stages(session: Session, student_id: UUID, changes: list[_StageChange]) -> None:
    """Thêm chặng vừa mở và ghi việc qua chặng; không bao giờ đổi chặng đã qua."""
    if not changes:  # người giữ khoá trước đã ghi đủ
        return
    now = now_utc()
    stmt = _insert(session, StudentStage).values([
        {
            "student_id": student_id, "stage_id": change.stage_id, "unlocked_at": now,
            "passed_at": now if change.passed_via else None, "passed_via": change.passed_via,
        }
        for change in changes
    ])
    session.exec(stmt.on_conflict_do_update(
        index_elements=["student_id", "stage_id"],
        set_={"passed_at": stmt.excluded.passed_at, "passed_via": stmt.excluded.passed_via},
        where=and_(StudentStage.passed_at.is_(None), stmt.excluded.passed_at.is_not(None)),
    ))
