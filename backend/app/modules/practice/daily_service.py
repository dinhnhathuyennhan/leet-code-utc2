"""Bài hôm nay (docs/proposals/practice-roadmap.md, mục 5).

Mỗi sinh viên có tối đa một dòng ``daily_problem`` mỗi ngày (giờ VN), ghi ở lần mở trang đầu
tiên. Dòng còn dùng được thì các lần sau chỉ đọc. Cần ghi thì khoá theo thứ tự
``user`` → ``problem`` (như ``submission_service``) và **đọc lại sau khi có khoá**, nhờ vậy hai
tab cùng mở lần đầu trong ngày ra cùng một bài.
"""

from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, func, select

from app.core.utils.datetime_utils import VN_TZ, now_utc, vn_day_start
from app.models import (
    DailyProblem,
    Enrollment,
    Exam,
    Lesson,
    Problem,
    ProblemSolve,
    RoadmapItem,
    RoadmapStage,
    StudentStage,
    Submission,
    User,
)
from app.modules.practice import progress, streak
from app.modules.practice.eligibility import eligible_problem_filters
from app.modules.practice.schemas import DailyProblemResponse, DailySource, TodayResponse
from app.modules.submissions.judge0.service import ACTIVE_STATUSES

_ONE_DAY = timedelta(days=1)
_ASSIGN_ATTEMPTS = 3
_LEVELS = ("easy", "medium", "hard")
_LEVEL_MIN_SOLVED = 3
_REVIEW_AFTER_DAYS = 30

_Choice = tuple[int, DailySource]  # (bài, nguồn)


def get_today(session: Session, current_user: User) -> TodayResponse:
    """Bài hôm nay và trạng thái lửa theo ngày giờ Việt Nam. Có thể commit ``session``."""
    now = now_utc()  # lấy đúng một lần cho cả request
    today = now.astimezone(VN_TZ).date()
    student_id = current_user.user_id  # sync_progress commit, làm hết hạn current_user

    # Đọc bài đang chờ trước khi bù: bài vừa chấm xong ở giữa hai bước vẫn được thấy ít nhất một lần
    waiting = streak.waiting_days(session, student_id, now)
    progress.sync_progress(session, student_id)
    problem = _read_daily(session, student_id, today)
    if problem is None:
        problem = _assign_daily(session, student_id, today, now)
        if problem is not None and problem.source == "review":
            # Sinh viên có thể đã nộp lại bài này hôm nay, trước khi nó được giao ôn. Hai bước ở
            # trên chưa biết đây là bài ôn nên chưa coi là đang chờ, cũng chưa ghi lửa
            waiting = streak.waiting_days(session, student_id, now)
            progress.sync_progress(session, student_id)
    return TodayResponse(
        date=today,
        problem=problem,
        streak=streak.get_streak(session, student_id, today, waiting),
    )


def is_daily_problem(session: Session, problem_id: int, student_id: UUID, today: date) -> bool:
    """Bài được giao cho sinh viên hôm nay hoặc hôm qua và còn bật luyện tập.

    Tính cả hôm qua để sinh viên mở bài trước nửa đêm vẫn nộp được sau đó.
    """
    return session.exec(
        select(DailyProblem.problem_id)
        .join(Problem, col(Problem.problem_id) == col(DailyProblem.problem_id))
        .where(
            DailyProblem.student_id == student_id,
            DailyProblem.problem_id == problem_id,
            col(DailyProblem.day).in_((today, today - _ONE_DAY)),
            col(Problem.practice_enabled).is_(True),
        )
        .limit(1)
    ).first() is not None


# ─── Đọc và ghi bài của một ngày ──────────────────────────────────────────────


def _read_daily(session: Session, student_id: UUID, today: date) -> DailyProblemResponse | None:
    """Bài đã giao cho ``today``, ``None`` nếu chưa giao hoặc phải đổi bài khác."""
    row = session.exec(
        select(
            DailyProblem.problem_id, DailyProblem.source, Problem.title, Problem.level,
            and_(*eligible_problem_filters()).label("eligible"),
            ProblemSolve.first_solved_at,
        )
        .join(Problem, col(Problem.problem_id) == col(DailyProblem.problem_id))
        .outerjoin(ProblemSolve, and_(
            col(ProblemSolve.problem_id) == col(DailyProblem.problem_id),
            col(ProblemSolve.student_id) == col(DailyProblem.student_id),
        ))
        .where(DailyProblem.student_id == student_id, DailyProblem.day == today)
    ).first()
    if row is None:
        return None

    def submitted_today(statuses: tuple[str, ...]) -> bool:
        return _has_submission_today(session, student_id, row.problem_id, row.source, today, statuses)

    if row.source == "review":
        done = submitted_today(("accepted",))
    else:
        solved_at = row.first_solved_at
        # Nộp từ hôm trước, hôm nay mới chấm xong: lửa thuộc hôm trước nên cần bài khác cho hôm nay
        if solved_at is not None and solved_at < vn_day_start(today):
            return None
        done = solved_at is not None and solved_at < vn_day_start(today + _ONE_DAY)
    # Bài bị tắt hoặc mất testcase vẫn giữ khi đang chấm. Bài ôn giữ cả khi máy chấm lỗi: mất dòng
    # này thì chấm lại đúng cũng không còn lửa; bài thường vẫn cho lửa dù đã đổi sang bài khác
    waiting = (*ACTIVE_STATUSES, "internal_error") if row.source == "review" else ACTIVE_STATUSES
    if not done and not row.eligible and not submitted_today(waiting):
        return None
    return DailyProblemResponse(
        problem_id=row.problem_id, title=row.title, level=row.level, source=row.source, done=done
    )


def _has_submission_today(
    session: Session,
    student_id: UUID,
    problem_id: int,
    source: DailySource,
    today: date,
    statuses: tuple[str, ...],
) -> bool:
    """Có bài nộp trong ngày ở một trong các trạng thái; bài ôn lại không tính bản sao trên lớp."""
    target = col(Problem.problem_id) if source == "review" else _bank_problem_id()
    return session.exec(
        select(Submission.submission_id)
        .join(Problem, col(Problem.problem_id) == col(Submission.problem_id))
        .where(
            Submission.student_id == student_id,
            target == problem_id,
            col(Submission.status).in_(statuses),
            Submission.submitted_datetime >= vn_day_start(today),
            Submission.submitted_datetime < vn_day_start(today + _ONE_DAY),
        )
        .limit(1)
    ).first() is not None


def _assign_daily(
    session: Session, student_id: UUID, today: date, now: datetime
) -> DailyProblemResponse | None:
    """Chọn và ghi bài cho ``today`` rồi commit; ``None`` nếu không còn bài để giao."""
    # FOR NO KEY UPDATE như lúc ghi tiến độ, để không chặn bài nộp trên lớp
    session.exec(
        select(User.user_id).where(User.user_id == student_id).with_for_update(key_share=True)
    ).first()
    daily = _read_daily(session, student_id, today)  # request giữ khoá trước có thể đã giao bài
    attempts = 0
    while daily is None and attempts < _ASSIGN_ATTEMPTS:
        attempts += 1
        choice = _choose(session, student_id, today, now)
        if choice is None:
            break
        problem_id, source = choice
        if _lock_eligible_problem(session, problem_id):
            _save_daily(session, student_id, today, problem_id, source)
            daily = _read_daily(session, student_id, today)
    session.commit()  # nhả khoá, kể cả khi không ghi gì
    return daily


def _lock_eligible_problem(session: Session, problem_id: int) -> bool:
    """Giữ bài khỏi bị xoá hoặc sửa tới hết transaction; ``False`` nếu Admin vừa xoá hay tắt.

    ``FOR KEY SHARE`` chỉ loại trừ với ``FOR UPDATE``, nên cách này chỉ đúng khi mọi đường sửa và
    xoá bài ngân hàng đều khoá bài bằng ``FOR UPDATE`` trước (``_get_bank_problem_for_update``
    trong ``problems/service.py``). Kiểm điều kiện bằng câu lệnh riêng sau khi có khoá, để thấy
    cả testcase vừa bị xoá.
    """
    session.exec(
        select(Problem.problem_id)
        .where(Problem.problem_id == problem_id)
        .with_for_update(read=True, key_share=True)
    ).first()
    return session.exec(
        select(Problem.problem_id).where(
            Problem.problem_id == problem_id, *eligible_problem_filters()
        )
    ).first() is not None


def _save_daily(
    session: Session, student_id: UUID, today: date, problem_id: int, source: DailySource
) -> None:
    """Ghi bài của ngày, thay bài cũ nếu có. Không commit."""
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    stmt = insert(DailyProblem).values(
        student_id=student_id, day=today, problem_id=problem_id, source=source
    )
    session.exec(stmt.on_conflict_do_update(
        index_elements=["student_id", "day"],
        set_={"problem_id": stmt.excluded.problem_id, "source": stmt.excluded.source},
    ))


# ─── Chọn bài ─────────────────────────────────────────────────────────────────


def _choose(session: Session, student_id: UUID, today: date, now: datetime) -> _Choice | None:
    """Bài đầu tiên tìm được theo thứ tự nguồn: chặng, phần còn lại, ngân hàng, ôn lại."""
    grading, failed = _waiting_problem_ids(session, student_id, today)
    outside_exam = _not_in_unfinished_exam(student_id, now)
    solved = select(ProblemSolve.problem_id).where(ProblemSolve.student_id == student_id)
    # Bài vừa chuyển sang accepted sau lần bù tiến độ thì chưa có trong problem_solve. Dùng alias vì
    # truy vấn ngoài cũng đọc Problem
    answered = aliased(Problem)
    solved_earlier = (
        select(func.coalesce(answered.source_problem_id, answered.problem_id))
        .join(Submission, col(Submission.problem_id) == answered.problem_id)
        .where(
            Submission.student_id == student_id,
            Submission.status == "accepted",
            Submission.submitted_datetime < vn_day_start(today),
        )
    )
    fresh = (
        *eligible_problem_filters(),
        col(Problem.problem_id).not_in(solved),
        col(Problem.problem_id).not_in(solved_earlier),
        col(Problem.problem_id).not_in(grading | failed),
        outside_exam,
    )
    return (
        _choose_from_stages(session, student_id, fresh)
        or _choose_from_bank(session, student_id, now, fresh)
        # Không loại bài bị lỗi máy chấm: bài ôn tính xong theo giờ nộp nên không bị lẫn ngày, và
        # sinh viên chỉ có một bài để ôn không bị mất bài của hôm nay vì lỗi hệ thống
        or _choose_review(session, student_id, today, grading, outside_exam)
    )


def _not_in_unfinished_exam(student_id: UUID, now: datetime):
    """Bài không có bản sao trong bài kiểm tra chưa đóng (kể cả chưa mở) của lớp sinh viên học.

    Áp dụng cho mọi nguồn lúc chọn, để không giao trước đề thi. Bài đã giao trong ngày rồi mới
    vào đề thì giữ nguyên: đổi bài giữa ngày sẽ cho sinh viên biết bài đó vừa vào đề.
    """
    copy = aliased(Problem)
    return ~(
        select(copy.problem_id)
        .join(Exam, col(Exam.exam_id) == copy.exam_id)
        .join(Enrollment, col(Enrollment.course_id) == col(Exam.course_id))
        .where(
            copy.source_problem_id == col(Problem.problem_id),
            Exam.close_at >= now,
            Enrollment.student_id == student_id,
        )
        .correlate(Problem)
        .exists()
    )


def _bank_problem_id():
    """Id bài ngân hàng của một bài nộp; bản sao trên lớp quy về bài nguồn."""
    return func.coalesce(Problem.source_problem_id, Problem.problem_id)


def _waiting_problem_ids(
    session: Session, student_id: UUID, today: date
) -> tuple[set[int], set[int]]:
    """Bài có bài nộp từ hôm trước chưa có kết quả: (đang chấm, máy chấm lỗi hôm qua).

    Nếu đúng thì giờ giải thuộc hôm trước, nên không giao làm bài hôm nay. Lỗi máy chấm chỉ xét
    hôm qua, vì bài lỗi có thể không bao giờ được chấm lại.
    """
    start = vn_day_start(today)
    grading: set[int] = set()
    failed: set[int] = set()
    for problem_id, status, submitted_at in session.exec(
        select(_bank_problem_id(), Submission.status, Submission.submitted_datetime)
        .select_from(Submission)
        .join(Problem, col(Problem.problem_id) == col(Submission.problem_id))
        .where(
            Submission.student_id == student_id,
            col(Submission.status).in_((*ACTIVE_STATUSES, "internal_error")),
            Submission.submitted_datetime < start,
        )
    ):
        if status in ACTIVE_STATUSES:
            grading.add(problem_id)
        elif submitted_at >= start - _ONE_DAY:
            failed.add(problem_id)
    return grading, failed


def _choose_from_stages(session: Session, student_id: UUID, fresh: tuple) -> _Choice | None:
    """Nguồn 1 và 2, chỉ xét các chặng đang công bố đã mở với sinh viên."""
    stages = session.exec(
        select(StudentStage.stage_id, StudentStage.passed_at)
        .join(RoadmapStage, col(RoadmapStage.stage_id) == col(StudentStage.stage_id))
        .where(StudentStage.student_id == student_id, RoadmapStage.status == "published")
        .order_by(col(RoadmapStage.position), col(RoadmapStage.stage_id))
    ).all()
    stage_order = {stage_id: index for index, (stage_id, _) in enumerate(stages)}
    items = session.exec(
        select(RoadmapItem.stage_id, RoadmapItem.section, RoadmapItem.problem_id)
        .join(Problem, col(Problem.problem_id) == col(RoadmapItem.problem_id))
        .where(col(RoadmapItem.stage_id).in_(stage_order), *fresh)
        .order_by(col(RoadmapItem.position), col(RoadmapItem.item_id))
    ).all()
    section_order = {section: index for index, section in enumerate(progress.REQUIRED_SECTIONS)}

    # min() giữ phần tử đầu khi bằng nhau, nên thứ tự position, item_id của truy vấn được giữ
    unpassed = [stage_id for stage_id, passed_at in stages if passed_at is None]
    required = [
        item for item in items
        if unpassed and item.stage_id == unpassed[-1] and item.section in section_order
    ]
    if required:
        return min(required, key=lambda item: section_order[item.section]).problem_id, "stage"
    if items:
        # Thử thách (không có trong section_order) của mọi chặng đứng trước bài bắt buộc còn sót
        return min(items, key=lambda item: (
            item.section in section_order,
            stage_order[item.stage_id],
            section_order.get(item.section, 0),
        )).problem_id, "extra"
    return None


def _choose_from_bank(
    session: Session, student_id: UUID, now: datetime, fresh: tuple
) -> _Choice | None:
    """Nguồn 3: bài không nằm trong chặng nào, bắt đầu từ level vừa sức."""
    solved_by_level = dict(session.exec(
        select(Problem.level, func.count())
        .join(ProblemSolve, col(ProblemSolve.problem_id) == col(Problem.problem_id))
        .where(ProblemSolve.student_id == student_id)
        .group_by(Problem.level)
    ).all())
    start = max(
        (
            index for index, level in enumerate(_LEVELS)
            if solved_by_level.get(level, 0) >= _LEVEL_MIN_SOLVED
        ),
        default=0,
    )
    levels = (*_LEVELS[start:], *reversed(_LEVELS[:start]))

    copy = aliased(Problem)
    open_class_copy = (
        select(copy.problem_id)
        .join(Lesson, col(Lesson.lesson_id) == copy.lesson_id)
        .join(Enrollment, col(Enrollment.course_id) == col(Lesson.course_id))
        .where(
            copy.source_problem_id == col(Problem.problem_id),
            copy.end_datetime >= now,
            Enrollment.student_id == student_id,
        )
        .correlate(Problem)
        .exists()
    )
    problem_id = session.exec(
        select(Problem.problem_id)
        .where(
            *fresh,
            col(Problem.problem_id).not_in(select(RoadmapItem.problem_id)),
            ~open_class_copy,
        )
        .order_by(
            case(
                {level: index for index, level in enumerate(levels)},
                value=Problem.level,
                else_=len(levels),
            ),
            col(Problem.problem_id),
        )
        .limit(1)
    ).first()
    return None if problem_id is None else (problem_id, "bank")


def _choose_review(
    session: Session, student_id: UUID, today: date, grading: set[int], outside_exam
) -> _Choice | None:
    """Nguồn 4: bài ngân hàng đã giải, ưu tiên giải lâu rồi và lâu chưa được giao ôn."""
    last_review = (
        select(DailyProblem.problem_id, func.max(DailyProblem.day).label("day"))
        .where(DailyProblem.student_id == student_id, DailyProblem.source == "review")
        .group_by(col(DailyProblem.problem_id))
        .subquery()
    )
    # Từ 30 ngày trước trở lên, tính theo ngày VN
    recent_from = vn_day_start(today - timedelta(days=_REVIEW_AFTER_DAYS - 1))
    problem_id = session.exec(
        select(Problem.problem_id)
        .join(ProblemSolve, col(ProblemSolve.problem_id) == col(Problem.problem_id))
        .outerjoin(last_review, last_review.c.problem_id == Problem.problem_id)
        .where(
            ProblemSolve.student_id == student_id,
            *eligible_problem_filters(),
            col(Problem.problem_id).not_in(grading),
            outside_exam,
        )
        .order_by(
            case((col(ProblemSolve.first_solved_at) < recent_from, 0), else_=1),
            last_review.c.day.nulls_first(),
            col(ProblemSolve.first_solved_at),
            col(Problem.problem_id),
        )
        .limit(1)
    ).first()
    return None if problem_id is None else (problem_id, "review")
