"""Bài kiểm tra có giờ (docs/api-design-exam.md).

Luồng của sinh viên: bắt đầu lượt → làm bài (chạy thử testcase mẫu, code tự lưu nháp; có thể
nộp riêng từng bài nhiều lần bằng ``submit_problem``, lấy điểm cao nhất)
→ kết thúc lượt (tự nộp / hết giờ / vi phạm giám sát) → ``finalize_attempt`` tạo một
``Submission`` cho mỗi bài có code và đưa vào hàng đợi chấm như bài nộp thường.

Server giữ giờ: ``deadline_at`` ghi lúc bắt đầu lượt. Lượt quá ``deadline_at + SUBMIT_GRACE``
mà client chưa nộp thì server tự chốt bằng bản nháp cuối (``expire_overdue_attempts``).
"""

import logging
import math
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.core import config
from app.core.dependencies import Role
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    InvalidFormatError,
    NotFoundError,
)
from app.core.utils.datetime_utils import as_utc, now_utc
from app.models import (
    Course,
    Enrollment,
    Exam,
    ExamAllowance,
    ExamAttempt,
    ExamDraft,
    Problem,
    Submission,
    Testcase,
    User,
)
from app.modules.courses import grade_service
from app.modules.courses.access import find_enrollment, get_manageable_course, get_viewable_course
from app.modules.exams.schemas import (
    AttemptProblemResult,
    AttemptResultResponse,
    AttemptStartResponse,
    AttemptSubmitRequest,
    AttemptSubmission,
    AttemptSummary,
    SubmitItem,
    DraftItem,
    ExamAllowanceRequest,
    ExamAttemptsResponse,
    ExamCreateRequest,
    ExamProblemForStudent,
    ExamProblemSummary,
    ExamResponse,
    ExamRunRequest,
    ExamSampleResponse,
    ExamStudentRow,
    ExamUpdateRequest,
    ProblemSubmitResponse,
    StudentExamResponse,
    TeacherAttemptDetailResponse,
    assert_valid_window,
)
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import ProblemCreateRequest
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.schemas import CodeRequest, RunResponse
from app.modules.submissions.judge0.signature.problem import (
    problem_languages,
    problem_starter_codes,
)
from app.modules.tags import service as tag_service
from app.modules.testcases.testcase_format import decode_testcase_value

logger = logging.getLogger(__name__)

# Client gửi nộp bài trễ hơn deadline trong khoảng này (độ trễ mạng) vẫn được nhận code kèm theo
SUBMIT_GRACE = timedelta(seconds=30)
# Chờ giữa hai lần nộp cùng một bài trong lượt: hạn chế dò test ẩn và giữ tải cho Judge0
SUBMIT_COOLDOWN = timedelta(seconds=30)

IN_PROGRESS = "in_progress"
SUBMITTED = "submitted"
SERVER_EXPIRED = "server_expired"

TEACHER_FORBIDDEN = "Bạn không có quyền quản lý bài kiểm tra của lớp này"


class AttemptEndedError(ConflictError):
    """Lượt đã nộp hoặc đã hết giờ. Mã riêng để client phân biệt với các 409 khác của "Chạy thử"."""
    error_code = "EXAM_ATTEMPT_ENDED"


class SubmitTooSoonError(AppError):
    """Nộp lại một bài khi chưa hết thời gian chờ."""
    status_code = 429
    error_code = "EXAM_SUBMIT_TOO_SOON"


# ==================== helpers chung ====================

def exam_status(exam: Exam) -> str:
    now = now_utc()
    if now < as_utc(exam.open_at):
        return "upcoming"
    if now >= as_utc(exam.close_at):
        return "closed"
    return "open"


def _get_exam_in_course(session: Session, course_id: str, exam_id: int) -> Exam:
    exam = session.get(Exam, exam_id)
    if exam is None or exam.course_id != course_id:
        raise NotFoundError("Không tìm thấy bài kiểm tra")
    return exam


def _lock_exam(session: Session, course_id: str, exam_id: int, *, shared: bool = False) -> Exam:
    """Khoá dòng ``exam`` tới hết transaction, trả dữ liệu mới nhất.

    Đổi/xoá đề lấy khoá ghi, bắt đầu lượt lấy khoá đọc (``shared``): hai việc này loại trừ
    nhau, còn nhiều sinh viên vẫn bắt đầu cùng lúc được.
    """
    exam = session.exec(
        select(Exam).where(Exam.exam_id == exam_id)
        .with_for_update(read=shared)
        .execution_options(populate_existing=True)
    ).first()
    if exam is None or exam.course_id != course_id:
        raise NotFoundError("Không tìm thấy bài kiểm tra")
    return exam


def _exam_problems(session: Session, exam_id: int) -> list[Problem]:
    return list(session.exec(
        select(Problem).where(Problem.exam_id == exam_id).order_by(Problem.problem_id)
    ).all())


def _attempt_count(session: Session, exam_id: int) -> int:
    return session.exec(
        select(func.count()).select_from(ExamAttempt).where(ExamAttempt.exam_id == exam_id)
    ).one()


def _assert_no_attempts(session: Session, exam: Exam, message: str) -> None:
    if _attempt_count(session, exam.exam_id):
        raise ConflictError(message)


def _used_attempts(session: Session, exam_id: int) -> dict[UUID, int]:
    """student_id -> số lượt đã bắt đầu (kể cả lượt đang làm)."""
    return dict(session.exec(
        select(ExamAttempt.student_id, func.count())
        .where(ExamAttempt.exam_id == exam_id)
        .group_by(ExamAttempt.student_id)
    ).all())


def _extra_by_student(session: Session, exam_id: int) -> dict[UUID, int]:
    """student_id -> số lượt được cấp thêm."""
    return {
        row.student_id: row.extra_attempts
        for row in session.exec(select(ExamAllowance).where(ExamAllowance.exam_id == exam_id)).all()
    }


def _assert_max_attempts_covers_used(session: Session, exam_id: int, max_attempts: int) -> None:
    extra = _extra_by_student(session, exam_id)
    for student_id, used in _used_attempts(session, exam_id).items():
        if used > max_attempts + extra.get(student_id, 0):
            raise ConflictError(
                f"Có sinh viên đã làm {used} lượt, không giảm số lượt tối đa xuống {max_attempts} được"
            )


def _extra_attempts(session: Session, exam_id: int, student_id: UUID) -> int:
    allowance = session.get(ExamAllowance, (exam_id, student_id))
    return allowance.extra_attempts if allowance else 0


def _summary(attempt: ExamAttempt, scores: dict[int, dict] | None = None) -> AttemptSummary:
    score = (scores or {}).get(attempt.attempt_id, {})
    return AttemptSummary(
        attempt_id=attempt.attempt_id,
        attempt_no=attempt.attempt_no,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        submitted_at=attempt.submitted_at,
        status=attempt.status,
        end_reason=attempt.end_reason,
        score=score.get("score"),
        grading=score.get("grading", False),
    )


def _best(attempts: list[ExamAttempt], scores: dict[int, dict]) -> float | None:
    values = [
        scores[attempt.attempt_id]["score"]
        for attempt in attempts
        if attempt.attempt_id in scores and scores[attempt.attempt_id]["score"] is not None
    ]
    return max(values) if values else None


def _exam_response(session: Session, exam: Exam, with_problems: bool = False) -> ExamResponse:
    problems = _exam_problems(session, exam.exam_id)
    tags = tag_service.tags_by_problem(session, [p.problem_id for p in problems]) if with_problems else {}
    return ExamResponse(
        exam_id=exam.exam_id,
        course_id=exam.course_id,
        title=exam.title,
        description=exam.description,
        duration_minutes=exam.duration_minutes,
        open_at=exam.open_at,
        close_at=exam.close_at,
        max_attempts=exam.max_attempts,
        status=exam_status(exam),
        problem_count=len(problems),
        attempt_count=_attempt_count(session, exam.exam_id),
        problems=[
            ExamProblemSummary(
                id=p.problem_id, code=p.report, title=p.title, level=p.level,
                total_number_testcase=p.total_number_testcase, tags=tags.get(p.problem_id, []),
            )
            for p in problems
        ] if with_problems else [],
    )


# ==================== giáo viên: quản lý bài kiểm tra ====================

def list_exams(session: Session, course_id: str, current_user: User) -> list[ExamResponse]:
    """GV/Admin: mọi bài kiểm tra của lớp. Sinh viên dùng ``list_student_exams``."""
    get_viewable_course(session, course_id, current_user)
    exams = session.exec(
        select(Exam).where(Exam.course_id == course_id).order_by(Exam.open_at, Exam.exam_id)
    ).all()
    return [_exam_response(session, exam) for exam in exams]


def get_exam(session: Session, course_id: str, exam_id: int, current_user: User) -> ExamResponse:
    get_viewable_course(session, course_id, current_user)
    return _exam_response(session, _get_exam_in_course(session, course_id, exam_id), with_problems=True)


def create_exam(
    session: Session, course_id: str, data: ExamCreateRequest, current_user: User
) -> ExamResponse:
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = Exam(course_id=course_id, created_at=now_utc(), **data.model_dump())
    session.add(exam)
    session.commit()
    session.refresh(exam)
    return _exam_response(session, exam, with_problems=True)


def update_exam(
    session: Session, course_id: str, exam_id: int, data: ExamUpdateRequest, current_user: User
) -> ExamResponse:
    """Sửa thông tin bài kiểm tra. Đổi thời lượng/khung giờ chỉ áp dụng cho lượt bắt đầu sau đó."""
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = _lock_exam(session, course_id, exam_id)
    updates = data.model_dump(exclude_unset=True)
    if data.max_attempts is not None and data.max_attempts < exam.max_attempts:
        _assert_max_attempts_covers_used(session, exam_id, data.max_attempts)
    for field, value in updates.items():
        if value is not None or field == "description":
            setattr(exam, field, value)
    assert_valid_window(as_utc(exam.open_at), as_utc(exam.close_at), exam.duration_minutes)
    # Lịch của bài trong đề luôn theo khung giờ bài kiểm tra
    for problem in _exam_problems(session, exam_id):
        problem.start_datetime = exam.open_at
        problem.end_datetime = exam.close_at
        session.add(problem)
    session.add(exam)
    session.commit()
    session.refresh(exam)
    return _exam_response(session, exam, with_problems=True)


def _delete_exam_problem_rows(session: Session, problem: Problem) -> None:
    for testcase in session.exec(select(Testcase).where(Testcase.problem_id == problem.problem_id)).all():
        session.delete(testcase)
    tag_service.delete_problem_tags(session, problem.problem_id)
    session.delete(problem)


def delete_exam(session: Session, course_id: str, exam_id: int, current_user: User) -> None:
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = _lock_exam(session, course_id, exam_id)
    _assert_no_attempts(session, exam, "Bài kiểm tra đã có sinh viên làm bài, không thể xoá")
    for problem in _exam_problems(session, exam_id):
        _delete_exam_problem_rows(session, problem)
    for allowance in session.exec(select(ExamAllowance).where(ExamAllowance.exam_id == exam_id)).all():
        session.delete(allowance)
    session.flush()
    session.delete(exam)
    session.commit()


def add_bank_problems(
    session: Session, course_id: str, exam_id: int, problem_ids: list[int], current_user: User
) -> ExamResponse:
    """Sao chép bài (ngân hàng hoặc bài trong lớp của mình) vào bài kiểm tra."""
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = _lock_exam(session, course_id, exam_id)
    _assert_no_attempts(session, exam, "Bài kiểm tra đã có sinh viên làm bài, không thể đổi đề")
    problem_ids = list(dict.fromkeys(problem_ids))
    problem_service.assert_can_copy_problems(session, problem_ids, current_user)
    sources, testcases_by_source = problem_service.load_copy_sources(session, problem_ids)
    for pid in problem_ids:
        problem_service.clone_problem(
            session, sources[pid], testcases_by_source[pid], exam.open_at, exam.close_at,
            exam_id=exam.exam_id,
        )
    session.commit()
    return _exam_response(session, exam, with_problems=True)


def create_exam_problem(
    session: Session, course_id: str, exam_id: int, data: ProblemCreateRequest, current_user: User
):
    """Tạo bài mới ngay trong bài kiểm tra (không để lại bản trong ngân hàng)."""
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = _lock_exam(session, course_id, exam_id)
    _assert_no_attempts(session, exam, "Bài kiểm tra đã có sinh viên làm bài, không thể đổi đề")
    problem = problem_service._insert_bank_problem(session, data, exam=exam)
    session.commit()
    session.refresh(problem)
    return problem_service._build_problem_detail_response(session, problem, course_id=course_id)


def get_exam_problem(
    session: Session, course_id: str, exam_id: int, problem_id: int, current_user: User
):
    """GV/Admin xem chi tiết một bài của đề (kể cả testcase ẩn)."""
    get_viewable_course(session, course_id, current_user)
    if current_user.role_id == Role.STUDENT:
        raise ForbiddenError("Bạn không có quyền xem đề khi chưa bắt đầu làm bài")
    _get_exam_in_course(session, course_id, exam_id)
    problem = session.get(Problem, problem_id)
    if problem is None or problem.exam_id != exam_id:
        raise NotFoundError("Không tìm thấy bài trong bài kiểm tra")
    return problem_service._build_problem_detail_response(session, problem, course_id=course_id)


def delete_exam_problem(
    session: Session, course_id: str, exam_id: int, problem_id: int, current_user: User
) -> None:
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    exam = _lock_exam(session, course_id, exam_id)
    _assert_no_attempts(session, exam, "Bài kiểm tra đã có sinh viên làm bài, không thể đổi đề")
    problem = session.get(Problem, problem_id)
    if problem is None or problem.exam_id != exam_id:
        raise NotFoundError("Không tìm thấy bài trong bài kiểm tra")
    _delete_exam_problem_rows(session, problem)
    session.commit()


def list_exam_attempts(
    session: Session, course_id: str, exam_id: int, current_user: User
) -> ExamAttemptsResponse:
    """GV/Admin: các lượt làm của từng sinh viên đang ghi danh."""
    get_viewable_course(session, course_id, current_user)
    if current_user.role_id == Role.STUDENT:
        raise ForbiddenError("Bạn không có quyền xem lượt làm bài của lớp")
    exam = _get_exam_in_course(session, course_id, exam_id)
    expire_overdue_attempts(session, exam_id=exam_id)
    students = session.exec(
        select(User).join(Enrollment, Enrollment.student_id == User.user_id)
        .where(Enrollment.course_id == course_id)
        .order_by(User.student_code, User.full_name)
    ).all()
    attempts = list(session.exec(
        select(ExamAttempt).where(ExamAttempt.exam_id == exam_id).order_by(ExamAttempt.attempt_no)
    ).all())
    scores = grade_service.exam_attempt_scores(
        session, attempts, {exam_id: _exam_problems(session, exam_id)}
    )
    allowances = _extra_by_student(session, exam_id)
    by_student: dict[UUID, list[ExamAttempt]] = {}
    for attempt in attempts:
        by_student.setdefault(attempt.student_id, []).append(attempt)
    rows = []
    for student in students:
        own = by_student.get(student.user_id, [])
        extra = allowances.get(student.user_id, 0)
        rows.append(ExamStudentRow(
            student_id=str(student.user_id),
            student_code=student.student_code,
            full_name=student.full_name,
            class_id=student.class_id,
            attempts_allowed=exam.max_attempts + extra,
            extra_attempts=extra,
            best_score=_best(own, scores),
            attempts=[_summary(attempt, scores) for attempt in own],
        ))
    return ExamAttemptsResponse(exam_id=exam_id, students=rows)


def grant_attempts(
    session: Session, course_id: str, exam_id: int, student_id: str,
    data: ExamAllowanceRequest, current_user: User,
) -> ExamAttemptsResponse:
    """Cấp thêm lượt cho một sinh viên, cộng dồn vào số lượt đã cấp trước đó."""
    get_manageable_course(course_id, session, current_user, TEACHER_FORBIDDEN)
    try:
        student_uuid = UUID(student_id)
    except ValueError:
        raise NotFoundError("Không tìm thấy sinh viên") from None
    # Cùng thứ tự khoá với start_attempt (đề rồi ghi danh): hai lần cấp cùng lúc đều được cộng
    exam = _lock_exam(session, course_id, exam_id, shared=True)
    enrollment = session.exec(
        select(Enrollment)
        .where(Enrollment.course_id == course_id, Enrollment.student_id == student_uuid)
        .with_for_update()
    ).first()
    if enrollment is None:
        raise NotFoundError("Sinh viên không thuộc lớp học này")
    allowance = session.get(ExamAllowance, (exam_id, student_uuid), populate_existing=True)
    if allowance is None:
        allowance = ExamAllowance(exam_id=exam_id, student_id=student_uuid, extra_attempts=0)
    allowance.extra_attempts += data.additional_attempts
    used = _used_attempts(session, exam_id).get(student_uuid, 0)
    total = exam.max_attempts + allowance.extra_attempts
    if total < used:
        session.rollback()
        raise ConflictError(f"Sinh viên đã làm {used} lượt, tổng số lượt không được thấp hơn ({total})")
    session.add(allowance)
    session.commit()
    return list_exam_attempts(session, course_id, exam_id, current_user)


def get_attempt_detail_for_teacher(
    session: Session, course_id: str, exam_id: int, attempt_id: int, current_user: User
) -> TeacherAttemptDetailResponse:
    get_viewable_course(session, course_id, current_user)
    if current_user.role_id == Role.STUDENT:
        raise ForbiddenError("Bạn không có quyền xem lượt làm bài của sinh viên khác")
    _get_exam_in_course(session, course_id, exam_id)
    attempt = session.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.exam_id != exam_id:
        raise NotFoundError("Không tìm thấy lượt làm bài")
    student = session.get(User, attempt.student_id)
    result = _attempt_result(session, attempt, include_code=True)
    return TeacherAttemptDetailResponse(
        **result.model_dump(),
        student_id=str(attempt.student_id),
        student_code=student.student_code if student else None,
        full_name=student.full_name if student else "",
    )


# ==================== sinh viên ====================

def _require_student_in_course(session: Session, course_id: str, current_user: User) -> Course:
    if current_user.role_id != Role.STUDENT:
        raise ForbiddenError("Chỉ sinh viên mới làm bài kiểm tra")
    course = session.get(Course, course_id)
    if course is None:
        raise NotFoundError("Không tìm thấy lớp học")
    if find_enrollment(session, course_id, current_user.user_id) is None:
        raise ForbiddenError("Bạn không có quyền làm bài trong lớp học này")
    return course


def _student_exam_response(session: Session, exam: Exam, student: User) -> StudentExamResponse:
    attempts = list(session.exec(
        select(ExamAttempt)
        .where(ExamAttempt.exam_id == exam.exam_id, ExamAttempt.student_id == student.user_id)
        .order_by(ExamAttempt.attempt_no)
    ).all())
    problems = _exam_problems(session, exam.exam_id)
    scores = grade_service.exam_attempt_scores(session, attempts, {exam.exam_id: problems})
    return StudentExamResponse(
        exam_id=exam.exam_id,
        course_id=exam.course_id,
        title=exam.title,
        description=exam.description,
        duration_minutes=exam.duration_minutes,
        open_at=exam.open_at,
        close_at=exam.close_at,
        status=exam_status(exam),
        problem_count=len(problems),
        attempts_allowed=exam.max_attempts + _extra_attempts(session, exam.exam_id, student.user_id),
        attempts_used=len(attempts),
        best_score=_best(attempts, scores),
        attempts=[_summary(attempt, scores) for attempt in attempts],
        server_now=now_utc(),
    )


def list_student_exams(session: Session, course_id: str, current_user: User) -> list[StudentExamResponse]:
    _require_student_in_course(session, course_id, current_user)
    expire_overdue_attempts(session, student_id=current_user.user_id)
    exams = session.exec(
        select(Exam).where(Exam.course_id == course_id).order_by(Exam.open_at, Exam.exam_id)
    ).all()
    return [_student_exam_response(session, exam, current_user) for exam in exams]


def get_student_exam(
    session: Session, course_id: str, exam_id: int, current_user: User
) -> StudentExamResponse:
    _require_student_in_course(session, course_id, current_user)
    exam = _get_exam_in_course(session, course_id, exam_id)
    expire_overdue_attempts(session, exam_id=exam_id, student_id=current_user.user_id)
    return _student_exam_response(session, exam, current_user)


def _problem_for_student(session: Session, problems: list[Problem]) -> list[ExamProblemForStudent]:
    problem_ids = [p.problem_id for p in problems]
    samples: dict[int, list[Testcase]] = {pid: [] for pid in problem_ids}
    if problem_ids:
        for testcase in session.exec(
            select(Testcase)
            .where(Testcase.problem_id.in_(problem_ids), Testcase.is_sample == True)  # noqa: E712
            .order_by(Testcase.testcase_id)
        ).all():
            samples[testcase.problem_id].append(testcase)
    tags = tag_service.tags_by_problem(session, problem_ids)
    return [
        ExamProblemForStudent(
            id=p.problem_id, code=p.report, title=p.title, description=p.description,
            constraints=p.constraints, level=p.level, time_limit_seconds=p.time_limit_seconds,
            tags=tags[p.problem_id],
            samples=[
                ExamSampleResponse(
                    input=decode_testcase_value(tc.input),
                    expected_output=decode_testcase_value(tc.expected_output),
                )
                for tc in samples[p.problem_id]
            ],
            starter_codes=problem_starter_codes(p),
            supported_languages=problem_languages(p),
        )
        for p in problems
    ]


def _check_can_start(session: Session, exam: Exam) -> list[Problem]:
    """Đang trong khung giờ mở đề và đề đã có bài; trả các bài của đề."""
    now = now_utc()
    if now < as_utc(exam.open_at):
        raise ConflictError("Bài kiểm tra chưa mở")
    if now >= as_utc(exam.close_at):
        raise ConflictError("Bài kiểm tra đã đóng")
    problems = _exam_problems(session, exam.exam_id)
    if not problems:
        raise ConflictError("Bài kiểm tra chưa có bài nào")
    return problems


def start_attempt(
    session: Session, course_id: str, exam_id: int, current_user: User
) -> AttemptStartResponse:
    _require_student_in_course(session, course_id, current_user)
    student_id = current_user.user_id

    def in_progress_ids() -> list[int]:
        return list(session.exec(
            select(ExamAttempt.attempt_id).where(
                ExamAttempt.exam_id == exam_id,
                ExamAttempt.student_id == student_id,
                ExamAttempt.status == IN_PROGRESS,
            )
        ).all())

    _check_can_start(session, _get_exam_in_course(session, course_id, exam_id))

    # Lượt dở (trang cũ bị đóng hoặc trình duyệt sập trước khi kịp nộp): chốt bằng bản nháp.
    # Làm trước khi khoá vì finalize_attempt commit, tức là nhả mọi khoá đang giữ.
    closed_previous = False
    for attempt_id in in_progress_ids():
        finalize_attempt(session, attempt_id, "page_leave")
        closed_previous = True

    # Khoá rồi kiểm tra lại: đề không đổi được nữa, và mỗi sinh viên chỉ có một request
    # bắt đầu lượt chạy tại một thời điểm.
    exam = _lock_exam(session, course_id, exam_id, shared=True)
    enrollment = session.exec(
        select(Enrollment)
        .where(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
        .with_for_update()
    ).first()
    if enrollment is None:
        raise ForbiddenError("Bạn không có quyền làm bài trong lớp học này")
    problems = _check_can_start(session, exam)
    if in_progress_ids():
        raise ConflictError("Lượt làm bài đã được bắt đầu ở nơi khác")

    used = session.exec(
        select(func.count()).select_from(ExamAttempt).where(
            ExamAttempt.exam_id == exam_id, ExamAttempt.student_id == student_id
        )
    ).one()
    allowed = exam.max_attempts + _extra_attempts(session, exam_id, student_id)
    if used >= allowed:
        raise ConflictError(f"Bạn đã dùng hết {allowed} lượt làm bài kiểm tra này")

    started_at = now_utc()
    deadline = min(started_at + timedelta(minutes=exam.duration_minutes), as_utc(exam.close_at))
    attempt = ExamAttempt(
        exam_id=exam_id, student_id=student_id, attempt_no=used + 1,
        started_at=started_at, deadline_at=deadline, status=IN_PROGRESS,
    )
    session.add(attempt)
    try:
        session.commit()
    except IntegrityError:
        # Chốt chặn cuối (uq_exam_attempt_no) nếu khoá ở trên không có tác dụng, vd SQLite
        session.rollback()
        raise ConflictError("Lượt làm bài đã được bắt đầu ở nơi khác") from None
    session.refresh(attempt)
    return AttemptStartResponse(
        attempt=_summary(attempt),
        server_now=now_utc(),
        problems=_problem_for_student(session, problems),
        closed_previous_attempt=closed_previous,
    )


def _own_attempt(session: Session, attempt_id: int, current_user: User) -> ExamAttempt:
    attempt = session.get(ExamAttempt, attempt_id)
    if attempt is None or attempt.student_id != current_user.user_id:
        raise NotFoundError("Không tìm thấy lượt làm bài")
    return attempt


def _past_grace(attempt: ExamAttempt) -> bool:
    return now_utc() > as_utc(attempt.deadline_at) + SUBMIT_GRACE


def _active_attempt(session: Session, attempt_id: int, current_user: User) -> ExamAttempt:
    """Lượt của chính sinh viên, đang làm và chưa hết giờ (quá hạn thì chốt luôn)."""
    attempt = _own_attempt(session, attempt_id, current_user)
    if attempt.status != IN_PROGRESS:
        raise AttemptEndedError("Lượt làm bài đã kết thúc")
    if _past_grace(attempt):
        finalize_attempt(session, attempt.attempt_id, SERVER_EXPIRED)
        raise AttemptEndedError("Đã hết giờ làm bài")
    return attempt


def _lock_in_progress(session: Session, attempt: ExamAttempt) -> bool:
    """Khoá dòng lượt trước khi ghi nháp; ``False`` nếu lượt vừa được chốt ở request khác.

    Lưu nháp và nộp bài có thể tới cùng lúc: không khoá thì cả hai cùng insert bản nháp đầu
    tiên của một bài và một bên lỗi trùng khoá.
    """
    locked = session.exec(
        select(ExamAttempt).where(ExamAttempt.attempt_id == attempt.attempt_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    return locked is not None and locked.status == IN_PROGRESS


def _save_drafts(
    session: Session, attempt: ExamAttempt, items: list[DraftItem], *, strict: bool = True
) -> None:
    """Upsert bản nháp. Không commit. Hàm gọi phải giữ khoá dòng lượt (``_lock_in_progress``).

    ``strict=False`` (khi nộp bài) bỏ qua mục không hợp lệ thay vì báo lỗi: một mục sai không
    được làm hỏng việc chốt lượt, nhất là khi nộp tự động lúc chuyển tab/rời trang.
    """
    if not items:
        return
    problems = {p.problem_id: p for p in _exam_problems(session, attempt.exam_id)}
    now = now_utc()
    for item in items:
        problem = problems.get(item.problem_id)
        if problem is None:
            if not strict:
                continue
            raise NotFoundError("Không tìm thấy bài trong bài kiểm tra")
        if item.language not in problem_languages(problem):
            if not strict:
                continue
            raise judge_service.UnsupportedLanguageError(
                f"Bài tập này chưa hỗ trợ chấm bằng {item.language}"
            )
        draft = session.get(ExamDraft, (attempt.attempt_id, item.problem_id))
        if draft is None:
            draft = ExamDraft(attempt_id=attempt.attempt_id, problem_id=item.problem_id)
        draft.language = item.language
        draft.code = item.code
        draft.updated_at = now
        session.add(draft)


def save_drafts(session: Session, attempt_id: int, items: list[DraftItem], current_user: User) -> None:
    attempt = _active_attempt(session, attempt_id, current_user)
    if not _lock_in_progress(session, attempt):
        session.rollback()
        raise AttemptEndedError("Lượt làm bài đã kết thúc")
    _save_drafts(session, attempt, items)
    session.commit()


def run_in_attempt(
    session: Session, attempt_id: int, data: ExamRunRequest, current_user: User
) -> RunResponse:
    attempt = _active_attempt(session, attempt_id, current_user)
    problem = session.get(Problem, data.problem_id)
    if problem is None or problem.exam_id != attempt.exam_id:
        raise NotFoundError("Không tìm thấy bài trong bài kiểm tra")
    return judge_service.run_samples(
        session, problem, CodeRequest(language=data.language, code=data.code), current_user
    )


def submit_problem(
    session: Session, attempt_id: int, problem_id: int, data: CodeRequest, current_user: User
) -> ProblemSubmitResponse:
    """Nộp một bài để chấm bằng mọi testcase mà không kết thúc lượt; nộp lại được nhiều lần."""
    attempt = _active_attempt(session, attempt_id, current_user)
    # Giữ khoá dòng lượt tới khi lưu: hai lần bấm nộp cùng lúc, hoặc nộp đúng lúc chốt lượt,
    # không tạo bài nộp thừa hay bài nộp sau khi lượt đã kết thúc
    if not _lock_in_progress(session, attempt):
        session.rollback()
        raise AttemptEndedError("Lượt làm bài đã kết thúc")
    draft = DraftItem(problem_id=problem_id, language=data.language, code=data.code)
    _save_drafts(session, attempt, [draft])
    problem = session.get(Problem, problem_id)
    if _is_untouched(problem, draft):
        raise InvalidFormatError("Bạn chưa làm bài này: code còn nguyên như code mẫu")
    if not problem.total_number_testcase:
        raise ConflictError("Bài tập chưa có testcase để chấm")
    now = now_utc()
    last = session.exec(
        select(Submission)
        .where(Submission.exam_attempt_id == attempt_id, Submission.problem_id == problem_id)
        .order_by(Submission.submission_id.desc())
        .limit(1)
    ).first()
    if last is not None:
        elapsed = now - as_utc(last.submitted_datetime)
        if last.status in judge_service.ACTIVE_STATUSES and elapsed < judge_service.PENDING_TTL:
            raise ConflictError("Lần nộp trước của bài này đang được chấm, vui lòng đợi kết quả")
        if elapsed < SUBMIT_COOLDOWN:
            wait = math.ceil((SUBMIT_COOLDOWN - elapsed).total_seconds())
            raise SubmitTooSoonError(f"Vui lòng đợi {wait} giây nữa rồi nộp lại bài này")
    submission = _new_submission(attempt, draft, now)
    session.add(submission)
    session.commit()
    grading_queue.enqueue(submission.submission_id)
    return ProblemSubmitResponse(
        submission_id=submission.submission_id,
        status="pending",
        cooldown_seconds=int(SUBMIT_COOLDOWN.total_seconds()),
    )


def _new_submission(attempt: ExamAttempt, draft: ExamDraft | DraftItem, now: datetime) -> Submission:
    return Submission(
        problem_id=draft.problem_id,
        student_id=attempt.student_id,
        language=draft.language,
        submitted_code=draft.code,
        status="pending",
        submitted_datetime=now,
        exam_attempt_id=attempt.attempt_id,
    )


def submit_attempt(
    session: Session, attempt_id: int, data: AttemptSubmitRequest, current_user: User
) -> AttemptResultResponse:
    """Sinh viên kết thúc lượt. Gọi lại khi lượt đã nộp thì trả kết quả hiện tại (idempotent)."""
    attempt = _own_attempt(session, attempt_id, current_user)
    if attempt.status == IN_PROGRESS:
        if data.items and not _past_grace(attempt) and _lock_in_progress(session, attempt):
            _save_drafts(session, attempt, _valid_submit_items(data.items), strict=False)
            session.flush()
        reason = SERVER_EXPIRED if _past_grace(attempt) else data.reason
        finalize_attempt(session, attempt.attempt_id, reason)
        session.refresh(attempt)
    return _attempt_result(session, attempt)


def _valid_submit_items(items: list[SubmitItem]) -> list[DraftItem]:
    """Giữ các mục hợp lệ như ``DraftItem``; mục sai bị bỏ (server dùng bản nháp đã lưu)."""
    valid = []
    for item in items:
        if item.language.strip() not in config.LANGUAGES:
            continue
        if len(item.code.encode("utf-8")) > config.MAX_CODE_BYTES:
            continue
        valid.append(DraftItem(problem_id=item.problem_id, language=item.language.strip(), code=item.code))
    return valid


def get_attempt_result(session: Session, attempt_id: int, current_user: User) -> AttemptResultResponse:
    attempt = _own_attempt(session, attempt_id, current_user)
    if attempt.status == IN_PROGRESS and _past_grace(attempt):
        finalize_attempt(session, attempt.attempt_id, SERVER_EXPIRED)
        session.refresh(attempt)
    return _attempt_result(session, attempt)


def _attempt_result(
    session: Session, attempt: ExamAttempt, include_code: bool = False
) -> AttemptResultResponse:
    problems = _exam_problems(session, attempt.exam_id)
    submissions: dict[int, list[Submission]] = {}
    for sub in session.exec(
        select(Submission).where(Submission.exam_attempt_id == attempt.attempt_id)
        .order_by(Submission.submission_id)
    ).all():
        submissions.setdefault(sub.problem_id, []).append(sub)
    scores = grade_service.exam_attempt_scores(session, [attempt], {attempt.exam_id: problems})
    results = []
    for problem in problems:
        own = submissions.get(problem.problem_id, [])
        sub = grade_service.counted_submission(own)
        results.append(AttemptProblemResult(
            problem_id=problem.problem_id,
            code=problem.report,
            title=problem.title,
            submitted=sub is not None,
            submission_id=sub.submission_id if sub else None,
            language=sub.language if sub else None,
            status=sub.status if sub else None,
            passed_count=sub.passed_count if sub else 0,
            total_testcases=problem.total_number_testcase,
            score=(
                grade_service.graded_score(problem, sub)
                if sub else (0.0 if attempt.status == SUBMITTED else None)
            ),
            compile_output=sub.compile_output if sub else None,
            submitted_code=sub.submitted_code if (sub and include_code) else None,
            submissions=[
                AttemptSubmission(
                    submission_id=item.submission_id,
                    submitted_datetime=item.submitted_datetime,
                    language=item.language,
                    status=item.status,
                    passed_count=item.passed_count,
                    score=grade_service.graded_score(problem, item),
                    compile_output=item.compile_output,
                    submitted_code=item.submitted_code if include_code else None,
                )
                for item in own
            ],
        ))
    return AttemptResultResponse(
        exam_id=attempt.exam_id, attempt=_summary(attempt, scores), problems=results,
    )


# ==================== chốt lượt ====================

def _is_untouched(problem: Problem, draft: ExamDraft | DraftItem) -> bool:
    """Bản nháp trống hoặc còn nguyên starter code: sinh viên chưa làm bài này."""
    code = draft.code.strip()
    if not code:
        return True
    starter = problem_starter_codes(problem).get(draft.language, "")
    return bool(starter.strip()) and code == starter.strip()


def finalize_attempt(session: Session, attempt_id: int, reason: str) -> bool:
    """Kết thúc lượt và nộp bản nháp của mọi bài; commit. ``False`` nếu lượt đã được chốt trước đó.

    Chỉ một nơi chốt được nhờ ``UPDATE ... WHERE status = 'in_progress'`` (an toàn khi client
    nộp cùng lúc với sweeper hay với request khác). Bài nộp cuối của mỗi bài được tạo trong
    cùng transaction với lần chốt; code đã nộp riêng trước đó (``submit_problem``) không chấm lại.
    """
    now = now_utc()
    result = session.execute(
        update(ExamAttempt)
        .where(ExamAttempt.attempt_id == attempt_id, ExamAttempt.status == IN_PROGRESS)
        .values(status=SUBMITTED, submitted_at=now, end_reason=reason)
    )
    if result.rowcount != 1:
        session.rollback()
        return False
    attempt = session.get(ExamAttempt, attempt_id)
    session.refresh(attempt)
    problems = {p.problem_id: p for p in _exam_problems(session, attempt.exam_id)}
    drafts = session.exec(select(ExamDraft).where(ExamDraft.attempt_id == attempt_id)).all()
    # Lần nộp lỗi hệ thống chấm thì không tính: nộp lại để có kết quả
    already_submitted = {
        (sub.problem_id, sub.language, sub.submitted_code)
        for sub in session.exec(
            select(Submission).where(Submission.exam_attempt_id == attempt_id)
        ).all()
        if sub.status != "internal_error"
    }
    created: list[Submission] = []
    for draft in drafts:
        problem = problems.get(draft.problem_id)
        # Bài chưa làm (trống hoặc nguyên starter code) không tạo bài nộp: tính 0 như bài không nộp
        if problem is None or _is_untouched(problem, draft):
            continue
        if draft.language not in problem_languages(problem) or not problem.total_number_testcase:
            continue
        if (draft.problem_id, draft.language, draft.code) in already_submitted:
            continue
        submission = _new_submission(attempt, draft, now)
        session.add(submission)
        created.append(submission)
    session.commit()
    for submission in created:
        grading_queue.enqueue(submission.submission_id)
    logger.info(
        "Chốt lượt thi %s (%s): %d bài nộp", attempt_id, reason, len(created)
    )
    return True


def expire_overdue_attempts(
    session: Session, exam_id: int | None = None, student_id: UUID | None = None
) -> int:
    """Chốt các lượt đã quá ``deadline_at + SUBMIT_GRACE`` mà client chưa nộp."""
    statement = select(ExamAttempt.attempt_id).where(
        ExamAttempt.status == IN_PROGRESS,
        ExamAttempt.deadline_at < now_utc() - SUBMIT_GRACE,
    )
    if exam_id is not None:
        statement = statement.where(ExamAttempt.exam_id == exam_id)
    if student_id is not None:
        statement = statement.where(ExamAttempt.student_id == student_id)
    count = 0
    for attempt_id in list(session.exec(statement).all()):
        if finalize_attempt(session, attempt_id, SERVER_EXPIRED):
            count += 1
    return count
