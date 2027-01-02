import json
import logging
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, update
from sqlmodel import Session, func, select

from app.core import config
from app.core.dependencies import Role
from app.modules.ai_review.preview_receipt import create_preview_receipt
from app.core.database import engine
from app.core.exceptions import ConflictError, ForbiddenError, InvalidFormatError, NotFoundError
from app.core.utils.datetime_utils import as_utc, now_utc
from app.models import Course, Exam, Lesson, Problem, Submission, Testcase, User
from app.modules.courses.access import (
    find_enrollment,
    get_lesson_in_course,
    get_problem_in_lesson,
)
from app.modules.practice import progress
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0.signature.drivers import build_source, cases_stdin
from app.modules.submissions.judge0.signature.problem import (
    problem_languages,
    require_problem_signature,
)
from app.modules.submissions.judge0.signature.result import (
    MARKER_PREFIX,
    extract_case_outputs,
    extract_result,
    json_outputs_match,
    new_result_marker,
    split_case_stderr,
)
from app.modules.submissions.judge0.judge0_client import (
    STATUS_ACCEPTED,
    Judge0Client,
    Judge0Error,
    Judge0Result,
    compute_limits,
)
from app.modules.submissions.judge0.schemas import (
    AdminPreviewRequest,
    CodeRequest,
    RunCaseResponse,
    RunResponse,
    SubmissionResultResponse,
)
from app.modules.submissions.service import get_visible_submission
from app.modules.testcases.testcase_format import decode_testcase_value

logger = logging.getLogger(__name__)

RUN_TIMEOUT_SECONDS = config.RUN_TIMEOUT_SECONDS
GRADING_TIMEOUT_SECONDS = config.GRADING_TIMEOUT_SECONDS
GRADE_RETRY_DELAY_SECONDS = config.GRADE_RETRY_DELAY_SECONDS
# Bài active quá hạn này bị coi là hỏng: không còn chặn sinh viên nộp lại, và thôi chấm thử lại
PENDING_TTL = timedelta(minutes=config.PENDING_TTL_MINUTES)
ACTIVE_STATUSES = ("pending", "processing")
# Thời hạn giữ quyền chấm một bài: worker gia hạn trong lúc chờ Judge0 (heartbeat). Quá hạn
# mà chưa gia hạn thì coi worker đã chết (backend bị dừng giữa chừng) và worker khác được nhận.
GRADING_LEASE = timedelta(seconds=config.GRADING_LEASE_SECONDS)
GRADING_HEARTBEAT = GRADING_LEASE / 4


class SubmissionClosedError(ForbiddenError):
    error_code = "SUBMISSION_CLOSED"


class UnsupportedLanguageError(InvalidFormatError):
    error_code = "UNSUPPORTED_LANGUAGE"


class JudgeBusyError(Judge0Error):
    error_code = "JUDGE_BUSY"


def _build_source(problem: Problem, language: str, code: str, marker: str | None = None) -> str:
    """Ghép code sinh viên với driver theo chữ ký của đề.

    Đề cũ chưa có chữ ký: 409 (cần import lại). Ngôn ngữ chữ ký không hỗ trợ hoặc đang
    tắt trên server: 422 ``UNSUPPORTED_LANGUAGE``.
    """
    signature = require_problem_signature(problem)
    if language not in problem_languages(problem):
        raise UnsupportedLanguageError(f"Bài tập này chưa hỗ trợ chấm bằng {language}")
    case_cpu, _ = compute_limits(problem.time_limit_seconds, language)
    return build_source(signature, language, code, marker or new_result_marker(), case_cpu)

_run_slots = threading.BoundedSemaphore(config.RUN_CONCURRENCY)
_practice_run_slots = threading.BoundedSemaphore(config.PRACTICE_RUN_CONCURRENCY)
_running_users: set[str] = set()
_running_lock = threading.Lock()


@contextmanager
def _run_slot(user_id: UUID | str, practice: bool = False):
    """Mỗi sinh viên một lượt Run tại một thời điểm, và giới hạn tổng số lượt Run đang chạy.

    Lớp học và khu luyện tập có hạn mức tổng riêng, nhưng dùng chung giới hạn mỗi sinh viên.
    """
    slots = _practice_run_slots if practice else _run_slots
    with _running_lock:
        if user_id in _running_users:
            raise ConflictError("Bạn đang có một lượt chạy thử, vui lòng đợi kết quả")
        if not slots.acquire(blocking=False):
            raise JudgeBusyError("Hệ thống đang có nhiều lượt chạy thử, vui lòng thử lại sau vài giây")
        _running_users.add(user_id)
    try:
        yield
    finally:
        with _running_lock:
            _running_users.discard(user_id)
        slots.release()


def _get_student_problem(
    session: Session, course_id: str, lesson_id: int, problem_id: int, current_user: User
) -> Problem:
    if find_enrollment(session, course_id, current_user.user_id) is None:
        raise ForbiddenError("Bạn không có quyền làm bài trong lớp học này")
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = get_problem_in_lesson(session, lesson, problem_id)
    if as_utc(problem.start_datetime) > now_utc():
        raise NotFoundError("Không tìm thấy bài tập trong buổi học")
    return problem

# Judge0 status "Compilation Error": chỉ có ở ngôn ngữ biên dịch, không phụ thuộc input
JUDGE0_STATUS_COMPILE_ERROR = 6
HIDDEN_COMPILE_ERROR_NOTE = (
    "Chương trình báo lỗi cú pháp khi chạy với testcase ẩn."
    " Chi tiết lỗi chỉ hiển thị khi lỗi xảy ra ở testcase mẫu."
)

INVALID_RESULT_NOTE = (
    "Kết quả trả về của hàm không hợp lệ: chương trình kết thúc trước khi hàm trả về,"
    " hoặc in thêm dữ liệu sau kết quả."
)


def _judge_case(
    result: Judge0Result, testcase: Testcase, marker: str,
) -> tuple[Judge0Result, str, Any]:
    """Trả về (result, status nội bộ, actual_output đã giải mã).

    Output của driver không hợp lệ (xem ``extract_result``) chấm Wrong Answer, kèm ghi
    chú trong ``stderr`` của result trả về để sinh viên biết lý do.
    """
    if not result.finished:
        return result, "internal_error", None
    if result.status_id != STATUS_ACCEPTED:
        return result, result.system_status, None
    actual = extract_result(result.stdout, marker)
    if actual is None:
        stderr = (
            f"{result.stderr.rstrip()}\n{INVALID_RESULT_NOTE}"
            if result.stderr
            else INVALID_RESULT_NOTE
        )
        return replace(result, stderr=stderr), "wrong_answer", None
    matched = json_outputs_match(testcase.expected_output, actual)
    return result, ("accepted" if matched else "wrong_answer"), json.loads(actual)


def _case_time(result: Judge0Result | None, status: str, problem: Problem, language: str) -> float | None:
    """Thời gian hiển thị của một test.

    Test bị dừng vì quá thời gian (wall clock) thì Judge0 trả `time` gần 0 (chỉ tính
    CPU), nên hiển thị giới hạn wall time để sinh viên hiểu vì sao bị dừng.
    """
    if status == "time_limit_exceeded":
        return compute_limits(problem.time_limit_seconds, language)[1]
    return result.time if result is not None else None


def _overall_status(statuses: list[str]) -> str:
    return next((s for s in statuses if s != "accepted"), "accepted")


def _run_judge(
    problem: Problem,
    data: CodeRequest,
    testcases: list[Testcase],
    timeout: float,
    tokens: list[str] | None = None,
    on_tokens: Callable[[list[str]], None] | None = None,
    heartbeat: Callable[[], None] | None = None,
    marker: str | None = None,
) -> list[tuple[Judge0Result, str, Any]]:
    """Chấm ``testcases`` trên Judge0.

    ``marker`` là dấu mốc kết quả của driver, phải trùng dấu mốc đã nhúng vào source lúc
    tạo ``tokens``. Không truyền thì sinh dấu mốc mới (Run/preview không chấm tiếp).
    """
    marker = marker or new_result_marker()
    source = _build_source(problem, data.language, data.code, marker)
    client = Judge0Client()
    try:
        if not tokens or len(tokens) != len(testcases):
            tokens = client.create_batch(
                source, data.language, [cases_stdin([tc.input]) for tc in testcases],
                problem.time_limit_seconds,
            )
            if on_tokens is not None:
                on_tokens(tokens)
        results = client.wait_for_results(tokens, timeout, heartbeat)
    finally:
        client.close()
    return [_judge_case(r, tc, marker) for r, tc in zip(results, testcases, strict=True)]


def _plan_runs(testcases: list[Testcase]) -> list[list[Testcase]]:
    """Chia testcase (giữ thứ tự) thành các lần chạy: tối đa ``JUDGE_CASES_PER_RUN`` testcase
    và ``JUDGE_RUN_MAX_BYTES`` byte input + expected output mỗi lần (testcase lớn hơn mức
    đó chạy một mình)."""
    runs: list[list[Testcase]] = []
    size = 0
    for testcase in testcases:
        weight = len(testcase.input.encode("utf-8")) + len(testcase.expected_output.encode("utf-8"))
        if (
            not runs
            or len(runs[-1]) >= config.JUDGE_CASES_PER_RUN
            or size + weight > config.JUDGE_RUN_MAX_BYTES
        ):
            runs.append([])
            size = 0
        runs[-1].append(testcase)
        size += weight
    return runs


def _run_limits(problem: Problem, language: str, count: int) -> tuple[float, float]:
    """Giới hạn (CPU, wall) của một lần chạy ``count`` testcase: đủ cho mọi testcase dùng hết
    giới hạn riêng, không vượt mức trần. Testcase nào vượt giới hạn riêng do backend tự xét."""
    cpu, _ = compute_limits(problem.time_limit_seconds, language)
    run_cpu = min(count * cpu, config.JUDGE0_MAX_CPU_TIME_SECONDS)
    run_wall = min(
        run_cpu * config.JUDGE0_WALL_TIME_FACTOR + config.JUDGE0_WALL_TIME_EXTRA_SECONDS,
        config.JUDGE0_MAX_WALL_TIME_SECONDS,
    )
    return run_cpu, run_wall


Judged = tuple[Judge0Result | None, str, Any]


def _split_run(
    result: Judge0Result, testcases: list[Testcase], marker: str, case_cpu: float,
) -> tuple[list[Judged | None], bool, int]:
    """Kết quả từng testcase của một lần chạy nhiều testcase.

    Trả về (kết quả, có lỗi trình biên dịch, vị trí testcase làm lần chạy dừng). Phần tử None =
    chưa kết luận được: testcase từ vị trí dừng trở đi (chương trình chết, output hỏng),
    hoặc testcase đã chạy xong nhưng dùng quá giới hạn CPU riêng. Testcase driver báo quá
    giờ (``timed_out``) là ``time_limit_exceeded`` luôn, không cần chạy lại.
    """
    count = len(testcases)
    if not result.finished:
        return [(result, "internal_error", None)] * count, False, count
    if result.status_id == JUDGE0_STATUS_COMPILE_ERROR:
        # Lỗi của trình biên dịch không phụ thuộc input: áp cho mọi testcase. Lỗi cú pháp
        # Python thì Judge0 báo là runtime error (``system_status`` đoán theo stderr), có thể
        # do code sinh viên raise lúc chạy một testcase và stderr chứa print của mọi
        # testcase trong lần chạy: xử lý như lần chạy bị dừng, testcase làm dừng được chạy
        # lại riêng.
        return [(result, "compile_error", None)] * count, True, count
    outputs = extract_case_outputs(result.stdout, marker, count)
    if result.status_id != STATUS_ACCEPTED and len(outputs) == count and not outputs[-1].timed_out:
        # Lỗi sau khi đã in đủ kết quả (vd lúc thoát): chạy lại riêng để kết luận như cũ.
        outputs = []
    stderrs = split_case_stderr(result.stderr, marker)
    judged: list[Judged | None] = []
    for index, testcase in enumerate(testcases):
        if index < len(outputs) and outputs[index].timed_out:
            # Driver đã dừng testcase vì vượt giới hạn riêng (cao hơn giới hạn thật).
            judged.append((
                replace(result, stderr=stderrs[index] if index < len(stderrs) else None),
                "time_limit_exceeded",
                None,
            ))
            continue
        if index >= len(outputs) or outputs[index].seconds > case_cpu:
            judged.append(None)
            continue
        output = outputs[index]
        # Testcase này đã chạy xong và in đủ kết quả, dù lần chạy chung dừng ở test sau.
        case_result = replace(
            result,
            status_id=STATUS_ACCEPTED,
            message=None,
            stdout=f"{marker}0:{output.seconds:.6f}:{output.json}",
            stderr=stderrs[index] if index < len(stderrs) else None,
            time=round(output.seconds, 3),
        )
        judged.append(_judge_case(case_result, testcase, marker))
    # Vị trí testcase làm lần chạy dừng (testcase quá giờ do driver báo đã có kết luận).
    stopped_at = len(outputs) - 1 if outputs and outputs[-1].timed_out else len(outputs)
    return judged, False, stopped_at


# Số vòng chạy chung tối đa; testcase còn lại sau đó chạy riêng từng cái.
BATCH_ROUNDS = 3


def _run_batched(
    problem: Problem,
    data: CodeRequest,
    testcases: list[Testcase],
    timeout: float,
    rerun: Callable[[list[Testcase]], list[Judged]],
    heartbeat: Callable[[], None] | None = None,
    marker: str | None = None,
    deadline: float | None = None,
) -> list[Judged]:
    """Chấm nhiều testcase trong mỗi lần chạy Judge0 (biên dịch một lần cho cả lần chạy).

    Mỗi vòng: chạy chung các testcase chưa có kết luận. Testcase làm lần chạy dừng (lỗi,
    quá giờ) và testcase quá giới hạn CPU riêng được chấm bằng ``rerun`` (chạy riêng như
    cách cũ, nên kết luận giống hệt); các testcase sau testcase làm dừng sang vòng sau.
    Testcase chạy riêng bị TLE thì các testcase chưa chạy được đánh dấu ``skipped`` (dừng
    sớm như cách cũ, tránh một bài lặp vô hạn chiếm máy chấm); chạy riêng bị lỗi biên dịch
    (lỗi cú pháp Python) thì các testcase chưa chạy cũng là ``compile_error`` như cách cũ.
    Sau ``BATCH_ROUNDS`` vòng, phần còn lại chạy riêng từng cái.

    ``deadline`` (``time.monotonic()``): mốc chung cho mọi lần chờ Judge0 (Run, preview), để
    tổng thời gian không vượt ``timeout`` dù phải chạy nhiều vòng.
    """
    marker = marker or new_result_marker()
    source = _build_source(problem, data.language, data.code, marker)
    case_cpu, _ = compute_limits(problem.time_limit_seconds, data.language)
    judged: list[Judged | None] = [None] * len(testcases)
    pending = list(range(len(testcases)))
    for _ in range(BATCH_ROUNDS):
        if not pending or _expired(deadline):
            break
        runs = _plan_runs([testcases[i] for i in pending])
        client = Judge0Client()
        try:
            tokens = client.create_batch(
                source,
                data.language,
                [cases_stdin([tc.input for tc in run_cases]) for run_cases in runs],
                problem.time_limit_seconds,
                limits=[_run_limits(problem, data.language, len(run_cases)) for run_cases in runs],
            )
            results = client.wait_for_results(tokens, _remaining(timeout, deadline), heartbeat)
        finally:
            client.close()

        culprits: list[int] = []
        later: list[int] = []
        stop = False
        compile_failed_on_rerun = False
        start = 0
        for run_cases, result in zip(runs, results, strict=True):
            indexes = pending[start : start + len(run_cases)]
            start += len(run_cases)
            run_judged, compile_failed, stopped_at = _split_run(result, run_cases, marker, case_cpu)
            if compile_failed:
                # Cùng một source: lỗi biên dịch thì mọi lần chạy đều lỗi như nhau.
                return [(result, "compile_error", None)] * len(testcases)
            for position, (index, item) in enumerate(zip(indexes, run_judged, strict=True)):
                if item is not None:
                    judged[index] = item
                    stop = stop or item[1] in _STOP_STATUSES
                elif position <= stopped_at:
                    culprits.append(index)  # quá giới hạn CPU riêng, hoặc làm lần chạy dừng
                else:
                    later.append(index)
        if culprits:
            logger.info(
                "Chạy lại riêng %d testcase (%s) sau lần chạy chung, còn %d testcase chạy vòng sau",
                len(culprits), data.language, len(later),
            )
            rerun_judged = rerun([testcases[i] for i in culprits])
            for index, item in zip(culprits, rerun_judged, strict=True):
                judged[index] = item
            stop = stop or any(status in _STOP_STATUSES for _, status, _ in rerun_judged)
            compile_failed_on_rerun = any(status == "compile_error" for _, status, _ in rerun_judged)
        if compile_failed_on_rerun or stop:
            fill = "compile_error" if compile_failed_on_rerun else SKIPPED_STATUS
            for index in later:
                judged[index] = (None, fill, None)
            later = []
        pending = later
    if pending and _expired(deadline):
        # Hết thời gian chung: không gửi thêm lên Judge0, báo lỗi hệ thống như khi chờ quá hạn.
        for index in pending:
            judged[index] = (None, "internal_error", None)
    elif pending:
        for index, item in zip(pending, rerun([testcases[i] for i in pending]), strict=True):
            judged[index] = item
    return judged  # type: ignore[return-value]


def _expired(deadline: float | None) -> bool:
    return deadline is not None and time.monotonic() >= deadline


def _remaining(timeout: float, deadline: float | None) -> float:
    """Thời gian chờ Judge0 còn lại: ``timeout``, nhưng không vượt ``deadline`` chung."""
    if deadline is None:
        return timeout
    return max(0.0, min(timeout, deadline - time.monotonic()))


def _judge_testcases(
    problem: Problem,
    data: CodeRequest,
    testcases: list[Testcase],
    timeout: float,
    heartbeat: Callable[[], None] | None = None,
    rerun: Callable[[list[Testcase]], list[Judged]] | None = None,
) -> list[Judged]:
    """Chấm cho Run / chạy thử của admin: chạy chung khi bật ``JUDGE_BATCH_TESTCASES``,
    không thì chạy riêng từng testcase như trước. Tổng thời gian chờ Judge0 (mọi vòng chạy
    chung và chạy lại riêng) không vượt ``timeout``."""
    deadline = time.monotonic() + timeout

    def run_each(cases: list[Testcase]) -> list[Judged]:
        return _run_judge(problem, data, cases, _remaining(timeout, deadline), heartbeat=heartbeat)

    rerun = rerun or run_each
    if not config.JUDGE_BATCH_TESTCASES:
        return rerun(testcases)
    return _run_batched(problem, data, testcases, timeout, rerun, heartbeat, deadline=deadline)

def run(
    session: Session,
    course_id: str,
    lesson_id: int,
    problem_id: int,
    data: CodeRequest,
    current_user: User,
) -> RunResponse:
    problem = _get_student_problem(session, course_id, lesson_id, problem_id, current_user)
    return run_problem(session, problem, data, current_user.user_id)


def run_problem(
    session: Session,
    problem: Problem,
    data: CodeRequest,
    user_id: UUID,
    *,
    practice: bool = False,
) -> RunResponse:
    """Chạy thử với testcase mẫu, dùng chung cho buổi học, bài kiểm tra và khu luyện tập.

    Người gọi đã kiểm tra quyền; hàm này đóng ``session``.
    """
    samples = list(
        session.exec(
            select(Testcase)
            .where(Testcase.problem_id == problem.problem_id, Testcase.is_sample == True)  # noqa: E712
            .order_by(Testcase.testcase_id)
        ).all()
    )
    if not samples:
        raise ConflictError("Bài tập chưa có testcase mẫu để chạy thử")
    session.close()  # trả kết nối DB về pool trước khi chờ Judge0 (tối đa RUN_TIMEOUT_SECONDS)

    with _run_slot(user_id, practice):
        judged = _judge_testcases(problem, data, samples, RUN_TIMEOUT_SECONDS)
    cases = [
        RunCaseResponse(
            index=index,
            status=status,
            input=decode_testcase_value(tc.input),
            expected_output=decode_testcase_value(tc.expected_output),
            actual_output=actual,
            stderr=(result.stderr or result.message) if result is not None else None,
            time=_case_time(result, status, problem, data.language),
        )
        for index, (tc, (result, status, actual)) in enumerate(zip(samples, judged, strict=True))
    ]
    compile_output = _compile_output_of(judged)
    return RunResponse(
        status=_overall_status([c.status for c in cases]),
        compile_output=compile_output,
        cases=cases,
    )


def run_admin_preview(
    session: Session, problem_id: int, data: AdminPreviewRequest, current_user: User,
) -> RunResponse:
    """Grade all current testcases without creating a student submission."""
    problem = session.get(Problem, problem_id)
    if problem is None:
        raise NotFoundError("Không tìm thấy bài tập")
    if current_user.role_id == Role.TEACHER and (
        problem.lesson_id is not None or problem.exam_id is not None
    ):
        # Kết quả có cả testcase ẩn: bài trong buổi học hay bài kiểm tra chỉ chủ lớp được chạy
        owner = (
            session.get(Lesson, problem.lesson_id) if problem.lesson_id is not None
            else session.get(Exam, problem.exam_id)
        )
        course = session.get(Course, owner.course_id) if owner else None
        if course is None or course.created_by != current_user.user_id:
            raise ForbiddenError("Teacher chỉ được chạy thử bài thuộc lớp mình phụ trách")
    testcases = list(session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem_id)
        .order_by(Testcase.testcase_id)
    ).all())
    if not testcases:
        raise ConflictError("Bài tập chưa có testcase để chạy thử")
    session.close()

    with _run_slot(current_user.user_id):
        judged = _judge_testcases(problem, data, testcases, GRADING_TIMEOUT_SECONDS)

    cases = [
        RunCaseResponse(
            index=index,
            status=status,
            input=decode_testcase_value(testcase.input),
            expected_output=decode_testcase_value(testcase.expected_output),
            actual_output=actual,
            stderr=(result.stderr or result.message) if result is not None else None,
            time=_case_time(result, status, problem, data.language),
        )
        for index, (testcase, (result, status, actual)) in enumerate(zip(testcases, judged, strict=True), start=1)
    ]
    overall_status = _overall_status([case.status for case in cases])
    return RunResponse(
        status=overall_status,
        compile_output=_compile_output_of(judged),
        cases=cases,
        review_token=create_preview_receipt(
            user_id=current_user.user_id, problem_id=problem_id, language=data.language,
            code=data.code, status=overall_status,
            passed_count=sum(case.status == "accepted" for case in cases), total_count=len(cases),
        ) if all(case.status != "internal_error" for case in cases) else None,
    )


def _compile_output_of(
    judged: list[tuple[Judge0Result, str, Any]],
    testcases: list[Testcase] | None = None,
) -> str | None:
    """Lấy output lỗi của testcase đầu tiên bị lỗi biên dịch.

    Với C/C++/Java, Judge0 trả lỗi ở `compile_output`. Với Python không có
    bước biên dịch nên lỗi cú pháp nằm ở `stderr` -> cần lấy cả hai.

    Truyền ``testcases`` khi kết quả sẽ hiển thị cho sinh viên (chấm bài nộp): stderr do
    code sinh viên điều khiển (vd ``raise SyntaxError(sys.stdin.read())``), nên chỉ lấy
    stderr từ testcase mẫu để không lộ input của testcase ẩn. Lỗi trình biên dịch thật
    (status 6) không phụ thuộc input nên lấy ở testcase nào cũng được.
    """
    found_hidden_error = False
    for index, (result, status, _) in enumerate(judged):
        if status != "compile_error" or result is None:
            continue
        if result.status_id == JUDGE0_STATUS_COMPILE_ERROR or testcases is None:
            return result.compile_output or result.stderr or result.message
        if testcases[index].is_sample:
            return result.stderr or result.message
        found_hidden_error = True
    return HIDDEN_COMPILE_ERROR_NOTE if found_hidden_error else None


def _require_submittable(problem: Problem, data: CodeRequest) -> None:
    """Bài phải có testcase và hỗ trợ ngôn ngữ đã chọn."""
    if not problem.total_number_testcase:
        raise ConflictError("Bài tập chưa có testcase để chấm")
    _build_source(problem, data.language, data.code)


def queued_since():
    """Biểu thức SQL: lúc bài vào hàng đợi (bài cũ chưa có ``queued_at`` thì lấy giờ nộp).

    Dùng cho khu luyện tập. ``submit`` trên lớp xét "đang chấm" theo ``submitted_datetime``.
    """
    return func.coalesce(Submission.queued_at, Submission.submitted_datetime)


def create_submission(
    session: Session, problem: Problem, data: CodeRequest, user_id: UUID
) -> Submission:
    """Thêm bài nộp ``pending`` rồi flush.

    Người gọi tự kiểm tra quyền và bài đang chấm, tự commit rồi enqueue.
    """
    _require_submittable(problem, data)
    now = now_utc()
    submission = Submission(
        problem_id=problem.problem_id,
        student_id=user_id,
        language=data.language,
        submitted_code=data.code,
        status="pending",
        submitted_datetime=now,
        queued_at=now,
    )
    session.add(submission)
    session.flush()
    return submission


def requeue_submission(session: Session, submission: Submission) -> None:
    """Đặt bài về ``pending`` để chấm lại từ đầu, giữ nguyên giờ nộp.

    Người gọi tự kiểm tra quyền và trạng thái, tự commit rồi enqueue.
    """
    submission.status = "pending"
    submission.queued_at = now_utc()
    submission.passed_count = 0
    submission.total_testcases = None
    submission.compile_output = None
    submission.judge_tokens = None
    submission.testcase_results = None
    submission.grading_claimed_at = None
    session.add(submission)


def submit(
    session: Session,
    course_id: str,
    lesson_id: int,
    problem_id: int,
    data: CodeRequest,
    current_user: User,
) -> Submission:
    problem = _get_student_problem(session, course_id, lesson_id, problem_id, current_user)
    if as_utc(problem.end_datetime) < now_utc():
        raise SubmissionClosedError("Bài tập đã hết hạn nộp")
    _require_submittable(problem, data)  # báo lỗi đề/ngôn ngữ trước lỗi "đang được chấm"

    active = session.exec(
        select(func.count())
        .select_from(Submission)
        .where(
            Submission.problem_id == problem_id,
            Submission.student_id == current_user.user_id,
            Submission.status.in_(ACTIVE_STATUSES),
            # Theo giờ nộp, không theo queued_at: giảng viên chấm lại bài cũ không được chặn nộp mới
            Submission.submitted_datetime >= now_utc() - PENDING_TTL,
        )
    ).one()
    if active:
        raise ConflictError("Bạn có bài nộp đang được chấm, vui lòng đợi kết quả")

    submission = create_submission(session, problem, data, current_user.user_id)
    session.commit()
    session.refresh(submission)
    return submission


class _SubmissionDeleted(Exception):
    """Bài nộp bị xoá (admin xoá khoá học) hoặc đã bị worker khác nhận chấm; dừng chấm, không retry."""


class _GradingClaim:
    """Quyền chấm một bài nộp, giữ bằng cột ``grading_claimed_at`` (lease).

    Mọi lần ghi của worker đều kèm điều kiện ``grading_claimed_at`` còn đúng giá trị
    worker đã ghi, nên worker đã mất quyền (lease hết hạn, worker khác nhận) không ghi
    đè được kết quả của worker mới.
    """

    def __init__(self, submission_id: int, claimed_at: datetime):
        self.submission_id = submission_id
        self.claimed_at = claimed_at

    def _owned(self):
        return and_(
            Submission.submission_id == self.submission_id,
            Submission.grading_claimed_at == self.claimed_at,
        )

    def _renew(self, what: str, **values: Any) -> None:
        renewed_at = now_utc()
        with Session(engine) as session:
            result = session.execute(
                update(Submission)
                .where(self._owned())
                .values(**values, grading_claimed_at=renewed_at)
            )
            session.commit()
        if result.rowcount == 0:
            logger.info(
                "Bài nộp %s đã bị xoá hoặc đã được worker khác nhận chấm trong lúc %s,"
                " bỏ qua kết quả",
                self.submission_id,
                what,
            )
            raise _SubmissionDeleted
        self.claimed_at = renewed_at

    def save_tokens(self, tokens: list[str], marker: str | None = None) -> None:
        """Lưu token Judge0 (kèm dấu mốc kết quả đã nhúng vào source) và gia hạn lease.

        Raise ``_SubmissionDeleted`` nếu đã mất quyền chấm.
        """
        values: dict[str, Any] = {"judge_tokens": tokens}
        if marker is not None:
            values["result_marker"] = marker
        self._renew("lưu token chấm", **values)

    def heartbeat(self) -> None:
        """Gọi trong vòng poll Judge0: gia hạn lease khi đã qua ``GRADING_HEARTBEAT``."""
        if now_utc() - self.claimed_at >= GRADING_HEARTBEAT:
            self._renew("gia hạn quyền chấm")

    def finish(self, **values: Any) -> bool:
        """Ghi kết quả và trả lại quyền chấm; ``False`` nếu bài đã bị xoá hoặc đã mất quyền."""
        with Session(engine) as session:
            result = session.execute(
                update(Submission)
                .where(self._owned())
                .values(**values, grading_claimed_at=None)
            )
            session.commit()
        return result.rowcount == 1


def _schedule_retry(submission_id: int, delay_seconds: float, practice: bool) -> None:
    """Hẹn chấm lại ở đúng hàng đợi của bài."""
    if practice:
        grading_queue.enqueue(submission_id, delay_seconds, practice=True)
    else:
        grading_queue.enqueue(submission_id, delay_seconds)


def _claim_submission(submission_id: int, practice: bool = False) -> _GradingClaim | None:
    """Nhận quyền chấm bằng một UPDATE có điều kiện (an toàn khi nhiều worker/backend cùng chạy).

    Nhận được khi bài đang ``pending``, hoặc ``processing`` mà lease đã hết hạn (worker cũ
    đã chết). Nếu bài đang được worker khác chấm thì hẹn kiểm tra lại lúc lease hết hạn,
    để bài không bị bỏ dở nếu worker đó chết trước khi chấm xong.
    """
    claimed_at = now_utc()
    with Session(engine) as session:
        result = session.execute(
            update(Submission)
            .where(
                Submission.submission_id == submission_id,
                or_(
                    Submission.status == "pending",
                    and_(
                        Submission.status == "processing",
                        or_(
                            Submission.grading_claimed_at.is_(None),
                            Submission.grading_claimed_at <= claimed_at - GRADING_LEASE,
                        ),
                    ),
                ),
            )
            .values(status="processing", grading_claimed_at=claimed_at)
        )
        session.commit()
        if result.rowcount == 1:
            return _GradingClaim(submission_id, claimed_at)
        current = session.exec(
            select(Submission.status, Submission.grading_claimed_at).where(
                Submission.submission_id == submission_id
            )
        ).first()
    if current is None:
        logger.info("Bài nộp %s đã bị xoá trước khi bắt đầu chấm, bỏ qua", submission_id)
    elif current.status == "processing" and current.grading_claimed_at is not None:
        expires_in = max(
            (as_utc(current.grading_claimed_at) + GRADING_LEASE - now_utc()).total_seconds(), 0
        )
        logger.info(
            "Bài nộp %s đang được worker khác chấm, kiểm tra lại sau %.0fs",
            submission_id,
            expires_in,
        )
        _schedule_retry(submission_id, expires_in + 1, practice)
    return None


SKIPPED_STATUS = "skipped"
_STOP_STATUSES = ("time_limit_exceeded",)


def _chunk_timeout(problem: Problem, language: str, size: int) -> float:
    """Thời gian chờ một lô: đủ cho mọi test TLE chạy tuần tự, không thấp hơn mức mặc định."""
    _, wall = compute_limits(problem.time_limit_seconds, language)
    return max(GRADING_TIMEOUT_SECONDS, size * wall + config.GRADING_CHUNK_EXTRA_SECONDS)


def _grade_in_chunks(
    problem: Problem,
    data: CodeRequest,
    testcases: list[Testcase],
    tokens: list[str] | None,
    on_tokens: Callable[[list[str]], None],
    heartbeat: Callable[[], None] | None = None,
    marker: str | None = None,
) -> list[tuple[Judge0Result | None, str, Any]]:
    """Chấm bài nộp: chạy chung nhiều testcase (``JUDGE_BATCH_TESTCASES``) hoặc riêng từng cái.

    Chạy chung không lưu token: backend khởi động lại giữa chừng thì chấm lại từ đầu (lần
    chạy chung ngắn). Có ``tokens`` đã lưu thì chấm tiếp theo cách chạy riêng.
    """
    if tokens or not config.JUDGE_BATCH_TESTCASES:
        return _grade_each_in_chunks(
            problem, data, testcases, tokens, on_tokens, heartbeat=heartbeat, marker=marker,
        )

    def rerun(cases: list[Testcase]) -> list[Judged]:
        # Testcase phải chạy lại riêng vẫn dừng sớm khi gặp TLE như trước.
        return _grade_each_in_chunks(
            problem, data, cases, None, lambda saved: None, heartbeat=heartbeat, marker=marker,
        )

    return _run_batched(
        problem, data, testcases, GRADING_TIMEOUT_SECONDS, rerun,
        heartbeat=heartbeat, marker=marker,
    )


def _grade_each_in_chunks(
    problem: Problem,
    data: CodeRequest,
    testcases: list[Testcase],
    tokens: list[str] | None,
    on_tokens: Callable[[list[str]], None],
    heartbeat: Callable[[], None] | None = None,
    marker: str | None = None,
) -> list[tuple[Judge0Result | None, str, Any]]:
    """Chạy riêng từng testcase, theo từng lô; lô có test TLE thì các test còn lại được đánh dấu `skipped`.

    Judge0 CE không huỷ được test đã gửi, nên chỉ có thể dừng ở ranh giới lô. `tokens`
    là token đã lưu của các lô trước (để chấm tiếp sau khi backend khởi động lại).
    """
    size = config.GRADING_CHUNK_SIZE if config.GRADING_CHUNK_SIZE > 0 else len(testcases)
    saved = list(tokens or [])
    judged: list[tuple[Judge0Result | None, str, Any]] = []
    for start in range(0, len(testcases), size):
        chunk = testcases[start : start + size]
        chunk_tokens = saved[start : start + len(chunk)]

        def remember(new_tokens: list[str], start: int = start) -> None:
            saved[start:] = new_tokens
            on_tokens(list(saved))

        judged += _run_judge(
            problem,
            data,
            chunk,
            _chunk_timeout(problem, data.language, len(chunk)),
            chunk_tokens if len(chunk_tokens) == len(chunk) else None,
            remember,
            heartbeat=heartbeat,
            marker=marker,
        )
        statuses = [status for _, status, _ in judged]
        if "compile_error" in statuses or any(s in _STOP_STATUSES for s in statuses):
            # Lỗi biên dịch thì mọi test đều lỗi như nhau; TLE thì chạy tiếp chỉ làm nghẽn
            fill = "compile_error" if "compile_error" in statuses else SKIPPED_STATUS
            judged += [(None, fill, None) for _ in testcases[len(judged):]]
            break
    return judged


def _testcase_results(
    problem: Problem,
    language: str,
    testcases: list[Testcase],
    judged: list[tuple[Judge0Result | None, str, Any]],
) -> list[dict]:
    return [
        {
            "testcase_id": testcase.testcase_id,
            "status": status,
            "time": _case_time(result, status, problem, language),
        }
        for testcase, (result, status, _) in zip(testcases, judged, strict=True)
    ]


def grade_submission(submission_id: int, practice: bool = False) -> None:
    """Chạy trong worker nền: mở Session riêng và không giữ kết nối DB trong lúc chờ Judge0.

    ``practice``: bài đang ở hàng đợi luyện tập, mọi lần hẹn chấm lại phải quay về hàng đợi đó.
    """
    claim = _claim_submission(submission_id, practice)
    if claim is None:
        return

    try:
        with Session(engine) as session:
            submission = session.get(Submission, submission_id)
            if submission is None:
                logger.info(
                    "Bài nộp %s đã bị xoá trước khi bắt đầu chấm, bỏ qua kết quả", submission_id
                )
                return
            problem = session.get(Problem, submission.problem_id)
            testcases = list(
                session.exec(
                    select(Testcase)
                    .where(Testcase.problem_id == submission.problem_id)
                    .order_by(Testcase.testcase_id)
                ).all()
            )
            data = CodeRequest(language=submission.language, code=submission.submitted_code)
            # Chấm tiếp token cũ thì phải đọc kết quả theo đúng dấu mốc đã nhúng lúc gửi.
            # Token không kèm dấu mốc, hoặc dấu mốc của driver đời trước (định dạng output
            # khác), thì không đọc được kết quả: gửi lại từ đầu.
            if (
                submission.judge_tokens
                and submission.result_marker
                and submission.result_marker.startswith(MARKER_PREFIX)
            ):
                tokens, marker = submission.judge_tokens, submission.result_marker
            else:
                tokens, marker = None, new_result_marker()
            queued_at = as_utc(submission.queued_at or submission.submitted_datetime)
    except Exception:
        # Vẫn đang giữ lease: hẹn chấm lại khi lease hết hạn thay vì để bài treo tới lần restart
        logger.exception("Không đọc được bài nộp để chấm, submission_id=%s", submission_id)
        _schedule_retry(submission_id, GRADING_LEASE.total_seconds() + 1, practice)
        return

    retry = False
    passed_count = 0
    compile_output = None
    results = None
    try:
        started = time.monotonic()
        judged = _grade_in_chunks(
            problem,
            data,
            testcases,
            tokens,
            lambda saved: claim.save_tokens(saved, marker),
            heartbeat=claim.heartbeat,
            marker=marker,
        )
        logger.info(
            "Chấm xong submission %s (%s, %d testcase) trong %.2fs",
            submission_id, data.language, len(testcases), time.monotonic() - started,
        )
        statuses = [status for _, status, _ in judged]
        status = _overall_status(statuses)
        passed_count = statuses.count("accepted")
        compile_output = _compile_output_of(judged, testcases)
        results = _testcase_results(problem, data.language, testcases, judged)
    except _SubmissionDeleted:
        return
    except Judge0Error:
        logger.warning("Judge0 không khả dụng khi chấm, submission_id=%s", submission_id)
        if now_utc() - queued_at > PENDING_TTL:
            status = "internal_error"
        else:
            status, retry = "pending", True
    except Exception:
        logger.exception("Chấm bài thất bại, submission_id=%s", submission_id)
        status = "internal_error"

    saved = claim.finish(
        status=status,
        passed_count=passed_count,
        total_testcases=None if retry else len(testcases),  # chưa chấm xong thì chưa chốt tổng
        compile_output=compile_output,
        testcase_results=results,
    )
    if not saved:
        logger.info(
            "Bài nộp %s bị xoá hoặc đã được worker khác nhận chấm trong lúc lưu kết quả chấm,"
            " bỏ qua",
            submission_id,
        )
        return

    if retry:
        _schedule_retry(submission_id, GRADE_RETRY_DELAY_SECONDS, practice)
    elif status == "accepted":
        # Kết quả đã commit: lỗi ghi tiến độ không được ảnh hưởng, phần thiếu được bù lần sau.
        try:
            progress.record_accepted(submission_id, engine)
        except Exception:
            logger.exception("Không ghi được tiến độ luyện tập, submission_id=%s", submission_id)


def regrade(session: Session, submission_id: int, current_user: User) -> Submission:
    submission = get_visible_submission(session, submission_id, current_user)[0]  # raise nếu không đủ quyền xem
    if submission.status != "internal_error":
        raise ConflictError("Chỉ chấm lại được bài bị lỗi hệ thống chấm")
    requeue_submission(session, submission)
    session.commit()
    session.refresh(submission)
    grading_queue.enqueue(submission.submission_id)
    return submission


def get_result(session: Session, submission_id: int, current_user: User) -> SubmissionResultResponse:
    submission = session.exec(
        select(
            Submission.submission_id,
            Submission.student_id,
            Submission.problem_id,
            Submission.status,
            Submission.passed_count,
            Submission.total_testcases,
            Submission.compile_output,
        ).where(Submission.submission_id == submission_id)
    ).first()
    if submission is None or submission.student_id != current_user.user_id:
        raise NotFoundError("Không tìm thấy bài nộp")
    total = submission.total_testcases
    if total is None:  # chưa chấm xong, hoặc chấm trước khi có cột này
        total = session.exec(
            select(func.count())
            .select_from(Testcase)
            .where(Testcase.problem_id == submission.problem_id)
        ).one()
    return SubmissionResultResponse(
        submission_id=submission.submission_id,
        status=submission.status,
        passed_count=submission.passed_count,
        total_testcases=total,
        compile_output=submission.compile_output,
    )
