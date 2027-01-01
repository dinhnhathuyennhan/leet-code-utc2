"""Làm bài và nộp bài ở khu luyện tập.

``submit``, ``regrade`` và ``rejudge_failed`` tự commit rồi tự đưa bài vào hàng đợi luyện tập;
router không enqueue.

**Thứ tự khoá: ``user`` → ``problem`` → ``submission``**, khoá xong mới đọc dữ liệu để kiểm tra.

- ``user``: mỗi sinh viên chỉ có một request nộp/chấm lại chạy tại một thời điểm.
- ``problem`` (``FOR SHARE``): các request nộp không chặn nhau, nhưng loại trừ với ``FOR UPDATE``
  lúc Admin sửa testcase. Request vào sau thấy testcase mới; Admin vào sau thấy bài đang chấm.
- ``submission``: chấm lại không ghi đè bài vừa được đưa vào hàng đợi hoặc vừa chấm xong.

``sync_progress`` commit session nên chỉ được gọi trước khi khoá.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy.orm import aliased, load_only
from sqlmodel import Session, col, func, select

from app.core.exceptions import ConflictError, NotFoundError
from app.core.utils.datetime_utils import VN_TZ, now_utc
from app.models import (
    ExamAttempt, Problem, ProblemSolve, RoadmapItem, Submission, Testcase, User,
)
from app.modules.practice import daily_service, progress
from app.modules.practice.schemas import (
    PracticeProblemResponse,
    PracticeSubmissionDetailResponse,
    PracticeSubmissionItem,
    PracticeSubmissionListResponse,
    RejudgeResponse,
)
from app.modules.problems.bank import BANK_PROBLEM_FILTER
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.schemas import CodeRequest, RunResponse
from app.modules.submissions.judge0.signature.problem import (
    problem_languages,
    problem_starter_codes,
)
from app.modules.submissions.testcase_results import build_testcase_results, result_by_testcase
from app.modules.tags import service as tag_service
from app.modules.testcases.testcase_format import testcase_to_api_values


# ─── Quyền vào bài ────────────────────────────────────────────────────────────


def _get_bank_problem(session: Session, problem_id: int, *, lock: bool = False) -> Problem:
    """Bài ngân hàng, 404 nếu không có hoặc là bài trong buổi học, bài kiểm tra.

    ``lock``: giữ ``FOR SHARE`` tới hết transaction và đọc lại dữ liệu mới nhất.
    """
    statement = select(Problem).where(
        Problem.problem_id == problem_id, *BANK_PROBLEM_FILTER
    )
    if lock:
        statement = statement.with_for_update(read=True).execution_options(populate_existing=True)
    problem = session.exec(statement).first()
    if problem is None:
        raise NotFoundError("Không tìm thấy bài tập")
    return problem


def _open_stage_id(session: Session, problem_id: int, student_id: UUID) -> int | None:
    """Chặng chứa bài, ``None`` nếu bài không thuộc chặng nào đang mở với sinh viên."""
    stage_id = session.exec(
        select(RoadmapItem.stage_id).where(RoadmapItem.problem_id == problem_id)
    ).first()
    return stage_id if stage_id in progress.unlocked_stage_ids(session, student_id) else None


def _can_open(session: Session, problem_id: int, student_id: UUID, today: date) -> bool:
    """Chặng đang mở, đã từng nộp, hoặc là bài hôm nay của ``today`` hay hôm trước đó."""
    if _open_stage_id(session, problem_id, student_id) is not None:
        return True
    submitted = session.exec(
        select(Submission.submission_id)
        .where(Submission.problem_id == problem_id, Submission.student_id == student_id)
        .limit(1)
    ).first() is not None
    return submitted or daily_service.is_daily_problem(session, problem_id, student_id, today)


def _get_open_problem(
    session: Session, problem_id: int, student_id: UUID, *, synced: bool = False
) -> Problem:
    """Bài mà sinh viên được vào, còn lại 404. Có thể commit ``session``.

    Chưa đạt thì bù tiến độ một lần rồi xét lại, vì sinh viên có thể mở thẳng link bài khi chưa
    từng vào trang lộ trình. ``synced``: nơi gọi vừa bù rồi, không làm lại.
    """
    today = now_utc().astimezone(VN_TZ).date()
    problem = _get_bank_problem(session, problem_id)
    can_open = _can_open(session, problem_id, student_id, today)
    if not can_open and not synced:
        progress.sync_progress(session, student_id)
        can_open = _can_open(session, problem_id, student_id, today)
        problem = _get_bank_problem(session, problem_id)  # commit làm hết hạn dữ liệu đã đọc
    if not can_open:
        raise NotFoundError("Không tìm thấy bài tập")
    _require_not_in_running_exam(session, problem_id, student_id)
    return problem


class ProblemInExamError(ConflictError):
    """Bài đang nằm trong lượt thi chưa nộp của chính sinh viên."""
    error_code = "PROBLEM_IN_EXAM"


def _require_not_in_running_exam(session: Session, problem_id: int, student_id: UUID) -> None:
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


# ─── Kiểm tra trước khi chạy, nộp, chấm lại ───────────────────────────────────


def _require_practice_enabled(problem: Problem) -> None:
    if not problem.practice_enabled:
        raise ConflictError("Bài tập đang tắt luyện tập")


def _require_testcases(session: Session, problem_id: int) -> None:
    """Đếm theo dòng testcase thật: máy chấm coi bài không có testcase nào là ``accepted``."""
    if session.exec(
        select(Testcase.testcase_id).where(Testcase.problem_id == problem_id).limit(1)
    ).first() is None:
        raise ConflictError("Bài tập chưa có testcase để chấm")


def _lock_student(session: Session, student_id: UUID) -> None:
    """Xếp hàng các lần nộp/chấm lại của một sinh viên tới khi transaction kết thúc.

    ``FOR NO KEY UPDATE`` như lúc ghi tiến độ, để không chặn bài nộp trên lớp của họ.
    """
    session.exec(
        select(User.user_id).where(User.user_id == student_id).with_for_update(key_share=True)
    ).first()


def _require_no_active_submission(
    session: Session, student_id: UUID, *, new_only: bool = False
) -> None:
    """409 nếu sinh viên có bài luyện tập đang chấm và chưa quá hạn chờ (như trên lớp).

    ``new_only``: bỏ qua bài đang được chấm lại (vào hàng đợi sau giờ nộp).
    """
    queued_since = judge_service.queued_since()
    statement = (
        select(Submission.submission_id)
        .join(Problem, col(Problem.problem_id) == col(Submission.problem_id))
        .where(
            *BANK_PROBLEM_FILTER,
            Submission.student_id == student_id,
            col(Submission.status).in_(judge_service.ACTIVE_STATUSES),
            queued_since >= now_utc() - judge_service.PENDING_TTL,
        )
        .limit(1)
    )
    if new_only:
        statement = statement.where(queued_since == Submission.submitted_datetime)
    if session.exec(statement).first() is not None:
        raise ConflictError("Bạn có bài luyện tập đang được chấm, vui lòng đợi kết quả")


# ─── Xem đề, chạy thử, nộp ────────────────────────────────────────────────────


def get_problem(
    session: Session, problem_id: int, current_user: User
) -> PracticeProblemResponse:
    """Đề và testcase mẫu; ``complexity`` chỉ có sau khi đã giải.

    Luôn bù tiến độ trước: kết quả ``accepted`` được commit trước khi tiến độ được ghi, mà giao
    diện tải lại đề ngay khi thấy ``accepted``.
    """
    student_id = current_user.user_id
    progress.sync_progress(session, student_id)
    problem = _get_open_problem(session, problem_id, student_id, synced=True)
    solved = problem_id in progress.solved_problem_ids(session, student_id)
    samples = session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem_id, col(Testcase.is_sample).is_(True))
        .order_by(col(Testcase.testcase_id))
    ).all()
    return PracticeProblemResponse(
        id=problem.problem_id,
        title=problem.title,
        description=problem.description,
        constraints=problem.constraints,
        level=problem.level,
        hint=problem.hint,
        complexity=problem.complexity if solved else None,
        time_limit_seconds=problem.time_limit_seconds,
        total_number_testcase=problem.total_number_testcase,
        tags=tag_service.tags_by_problem(session, [problem_id])[problem_id],
        starter_codes=problem_starter_codes(problem),
        supported_languages=problem_languages(problem),
        testcases=[
            {"id": case.testcase_id, **testcase_to_api_values(case), "is_sample": True}
            for case in samples
        ],
        stage_id=_open_stage_id(session, problem_id, student_id),
        solved=solved,
    )


def run(
    session: Session, problem_id: int, data: CodeRequest, current_user: User
) -> RunResponse:
    """Chạy thử với testcase mẫu, không tạo bài nộp."""
    student_id = current_user.user_id  # run_problem đóng session, không đọc current_user sau đó
    problem = _get_open_problem(session, problem_id, student_id)
    _require_practice_enabled(problem)
    return judge_service.run_problem(session, problem, data, student_id, practice=True)


def submit(
    session: Session, problem_id: int, data: CodeRequest, current_user: User
) -> Submission:
    """Nộp bài. Đợt chấm lại đang chạy không chặn, chỉ bài mới nộp đang chấm mới chặn."""
    student_id = current_user.user_id
    _get_open_problem(session, problem_id, student_id)

    _lock_student(session, student_id)
    problem = _get_bank_problem(session, problem_id, lock=True)
    _require_practice_enabled(problem)
    _require_testcases(session, problem_id)
    _require_no_active_submission(session, student_id, new_only=True)

    submission = judge_service.create_submission(session, problem, data, student_id)
    session.commit()
    session.refresh(submission)
    grading_queue.enqueue(submission.submission_id, practice=True)
    return submission


# ─── Lịch sử và chi tiết ──────────────────────────────────────────────────────


def _own_submissions(*entities, student_id: UUID):
    """Bài nộp luyện tập của chính sinh viên (bài nộp trên lớp không thuộc phạm vi này)."""
    return (
        select(*entities)
        .select_from(Submission)
        .join(Problem, col(Problem.problem_id) == col(Submission.problem_id))
        .where(Submission.student_id == student_id, *BANK_PROBLEM_FILTER)
    )


def _submission_fields(submission: Submission, problem: Problem) -> dict:
    """Các field chung của một dòng lịch sử và trang chi tiết."""
    total = submission.total_testcases
    return {
        "id": submission.submission_id,
        "problem_id": problem.problem_id,
        "problem_title": problem.title,
        "language": submission.language,
        "status": submission.status,
        "passed_count": submission.passed_count,
        "total_testcases": problem.total_number_testcase if total is None else total,
        "submitted_datetime": submission.submitted_datetime,
    }


def list_submissions(
    session: Session,
    current_user: User,
    *,
    problem_id: int | None,
    page: int,
    page_size: int,
) -> PracticeSubmissionListResponse:
    """Lịch sử nộp bài luyện tập của chính mình, mới nhất trước."""
    student_id = current_user.user_id
    filters = []
    if problem_id is not None:
        _get_bank_problem(session, problem_id)
        filters.append(Submission.problem_id == problem_id)

    total = session.exec(
        _own_submissions(func.count(col(Submission.submission_id)), student_id=student_id)
        .where(*filters)
    ).one()
    rows = session.exec(
        _own_submissions(Submission, Problem, student_id=student_id)
        .where(*filters)
        .options(
            load_only(
                Submission.submission_id,
                Submission.language,
                Submission.status,
                Submission.passed_count,
                Submission.total_testcases,
                Submission.submitted_datetime,
                raiseload=True,
            ),
            load_only(
                Problem.problem_id, Problem.title, Problem.total_number_testcase, raiseload=True
            ),
        )
        .order_by(
            col(Submission.submitted_datetime).desc(), col(Submission.submission_id).desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PracticeSubmissionListResponse(
        items=[
            PracticeSubmissionItem(**_submission_fields(submission, problem))
            for submission, problem in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def _testcases_changed(submission: Submission, updated_at: datetime | None) -> bool:
    """Testcase của đề đã sửa sau lần gần nhất bài vào hàng đợi chấm."""
    return updated_at is not None and updated_at > (
        submission.queued_at or submission.submitted_datetime
    )


def get_submission(
    session: Session, submission_id: int, current_user: User
) -> PracticeSubmissionDetailResponse:
    """Chi tiết bài nộp của chính mình; testcase ẩn chỉ có trạng thái, không có dữ liệu."""
    row = session.exec(
        _own_submissions(Submission, Problem, student_id=current_user.user_id)
        .where(Submission.submission_id == submission_id)
    ).first()
    if row is None:
        raise NotFoundError("Không tìm thấy bài nộp")
    submission, problem = row
    _require_not_in_running_exam(session, problem.problem_id, current_user.user_id)
    testcases = list(session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem.problem_id)
        .order_by(col(Testcase.testcase_id))
    ).all())
    changed = _testcases_changed(submission, problem.testcases_updated_at)
    results = {} if changed else result_by_testcase(submission)
    return PracticeSubmissionDetailResponse(
        **_submission_fields(submission, problem),
        submitted_code=submission.submitted_code,
        compile_output=submission.compile_output,
        testcases=[
            {
                "id": case.testcase_id,
                **testcase_to_api_values(case),
                "is_sample": True,
                "status": results.get(case.testcase_id, {}).get("status"),
                "time": results.get(case.testcase_id, {}).get("time"),
            }
            for case in testcases
            if case.is_sample
        ],
        testcase_results=[] if changed else build_testcase_results(submission, testcases),
        testcases_changed=changed,
    )


# ─── Chấm lại ─────────────────────────────────────────────────────────────────


def regrade(session: Session, submission_id: int, current_user: User) -> Submission:
    """Sinh viên chấm lại bài của chính mình khi trạng thái là ``internal_error``."""
    student_id = current_user.user_id
    problem_id = session.exec(
        _own_submissions(Submission.problem_id, student_id=student_id)
        .where(Submission.submission_id == submission_id)
    ).first()
    if problem_id is None:
        raise NotFoundError("Không tìm thấy bài nộp")
    _require_not_in_running_exam(session, problem_id, student_id)

    _lock_student(session, student_id)
    _get_bank_problem(session, problem_id, lock=True)
    submission = session.exec(
        _own_submissions(Submission, student_id=student_id)
        .where(Submission.submission_id == submission_id)
        .with_for_update(of=Submission)
        .execution_options(populate_existing=True)
    ).first()
    if submission is None:
        raise NotFoundError("Không tìm thấy bài nộp")
    if submission.status != "internal_error":
        raise ConflictError("Chỉ chấm lại được bài bị lỗi hệ thống chấm")
    _require_testcases(session, problem_id)
    _require_no_active_submission(session, student_id)

    judge_service.requeue_submission(session, submission)
    session.commit()
    session.refresh(submission)
    grading_queue.enqueue(submission.submission_id, practice=True)
    return submission


def rejudge_failed(session: Session, problem_id: int) -> RejudgeResponse:
    """Admin chấm lại các bài nộp luyện tập chưa đạt của một bài.

    Bỏ qua bài đang chấm và sinh viên đã giải. Commit cả loạt rồi mới đưa vào hàng đợi: backend
    dừng giữa chừng thì ``grading_queue.start()`` nhặt lại phần chưa kịp đưa vào.
    """
    _get_bank_problem(session, problem_id, lock=True)
    _require_testcases(session, problem_id)

    recorded = select(ProblemSolve.student_id).where(ProblemSolve.problem_id == problem_id)
    # Bài đạt (kể cả bản sao trên lớp) mà tiến độ chưa kịp ghi cũng là đã giải
    accepted = aliased(Submission)
    solved = aliased(Problem)
    unrecorded = (
        select(accepted.student_id)
        .join(solved, solved.problem_id == accepted.problem_id)
        .where(
            accepted.status == "accepted",
            func.coalesce(solved.source_problem_id, solved.problem_id) == problem_id,
        )
    )
    submissions = session.exec(
        select(Submission)
        .where(
            Submission.problem_id == problem_id,
            col(Submission.status).not_in((*judge_service.ACTIVE_STATUSES, "accepted")),
            col(Submission.student_id).not_in(recorded),
            col(Submission.student_id).not_in(unrecorded),
        )
        .options(load_only(Submission.submission_id))  # có thể rất nhiều bài, không kéo code
        .order_by(col(Submission.submission_id))
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    submission_ids = [submission.submission_id for submission in submissions]
    for submission in submissions:
        judge_service.requeue_submission(session, submission)
    session.commit()

    for submission_id in submission_ids:
        grading_queue.enqueue(submission_id, practice=True)
    return RejudgeResponse(queued=len(submission_ids))
