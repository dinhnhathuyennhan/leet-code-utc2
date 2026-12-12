"""Chạy thử (Run) và nộp bài (Submit) của sinh viên, cùng hàng đợi chấm.

- ``_overall_status``: trạng thái chung lấy lỗi đầu tiên theo thứ tự testcase.
- ``submit``: chặn khi chưa ghi danh, bài chưa mở, đã hết hạn, chưa có testcase, ngôn ngữ
  không được bài hỗ trợ, đang có bài chấm dở; hợp lệ thì tạo bài nộp ``pending``.
- ``run``: chỉ gửi testcase mẫu lên Judge0, không tạo bài nộp, mỗi sinh viên một lượt.
- ``grading_queue``: khôi phục bài dở dang lúc khởi động, hẹn giờ chấm lại.

Judge0 được thay bằng hàm giả (``_run_judge``) nên test không cần Judge0 thật.
"""

from datetime import timedelta

import pytest
from sqlmodel import Session, select

from app.core import config
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.utils.datetime_utils import now_utc
from app.models.entities import Submission
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.support.fixtures.builders import (
    make_enrollment,
    make_submission,
    make_testcase,
    make_user,
)

pytest_plugins = ("tests.support.fixtures.submission_fixtures",)

PY_CODE = CodeRequest(language="python", code="def two_sum(nums, target):\n    return [0, 1]\n")


@pytest.fixture
def open_problem(session: Session, submission_problem, submission_course, submission_student):
    """Bài đang mở (hôm qua → ngày mai), có 2 testcase mẫu + 1 ẩn, sinh viên đã ghi danh."""
    submission_problem.start_datetime = now_utc() - timedelta(days=1)
    submission_problem.end_datetime = now_utc() + timedelta(days=1)
    make_testcase(session, submission_problem, is_sample=True)
    make_testcase(session, submission_problem, is_sample=True)
    make_testcase(session, submission_problem, is_sample=False)
    submission_problem.total_number_testcase = 3
    make_enrollment(session, submission_course, submission_student)
    session.commit()
    return submission_problem


def _ids(problem) -> tuple:
    return "CS101", problem.lesson_id, problem.problem_id  # CS101: submission_course


def _accepted() -> Judge0Result:
    return Judge0Result(
        token="t", status_id=STATUS_ACCEPTED, stdout="", stderr=None,
        compile_output=None, message=None, time=0.01, memory=1000,
    )


# ---------------------------------------------------------------- _overall_status
@pytest.mark.parametrize(
    "statuses,expected",
    [
        (["accepted", "accepted"], "accepted"),
        ([], "accepted"),
        (["accepted", "wrong_answer", "time_limit_exceeded"], "wrong_answer"),
        (["time_limit_exceeded", "wrong_answer"], "time_limit_exceeded"),
        (["compile_error", "compile_error"], "compile_error"),
        (["accepted", "skipped"], "skipped"),
    ],
)
def test_overall_status_is_first_non_accepted(statuses, expected):
    assert judge_service._overall_status(statuses) == expected


# ----------------------------------------------------------------------- submit
class TestSubmit:
    def test_valid_submission_is_saved_as_pending(self, session, open_problem, submission_student):
        submission = judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)

        assert submission.status == "pending"
        assert submission.language == "python"
        assert submission.student_id == submission_student.user_id

    def test_student_not_enrolled_is_forbidden(self, session, open_problem):
        outsider = make_user(session, "SV999", 3)
        with pytest.raises(ForbiddenError):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, outsider)

    def test_problem_not_open_yet_is_hidden(self, session, open_problem, submission_student):
        open_problem.start_datetime = now_utc() + timedelta(hours=1)
        session.commit()

        with pytest.raises(NotFoundError):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)

    def test_submission_after_deadline_is_closed(self, session, open_problem, submission_student):
        open_problem.end_datetime = now_utc() - timedelta(minutes=1)
        session.commit()

        with pytest.raises(judge_service.SubmissionClosedError):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)
        assert session.exec(select(Submission)).all() == []

    def test_problem_without_testcases_cannot_be_submitted(
        self, session, open_problem, submission_student
    ):
        open_problem.total_number_testcase = 0
        session.commit()

        with pytest.raises(ConflictError):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)

    def test_language_the_signature_cannot_express_is_rejected(
        self, session, open_problem, submission_student
    ):
        # Kiểu any chỉ có Python/JavaScript: Java không chấm được đề này
        open_problem.signature = {
            "function_name": "two_sum",
            "params": [{"name": "data", "type": "any"}],
            "return_type": "int",
        }
        session.add(open_problem)
        session.commit()
        java = CodeRequest(language="java", code="class Solution {}")

        with pytest.raises(judge_service.UnsupportedLanguageError):
            judge_service.submit(session, *_ids(open_problem), java, submission_student)
        assert session.exec(select(Submission)).all() == []

    def test_legacy_problem_without_signature_needs_reimport(
        self, session, open_problem, submission_student
    ):
        open_problem.signature = None
        session.add(open_problem)
        session.commit()

        with pytest.raises(ConflictError, match="Bài tập cần được import lại theo định dạng mới"):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)
        assert session.exec(select(Submission)).all() == []

    def test_second_submission_while_grading_is_rejected(
        self, session, open_problem, submission_student
    ):
        judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)

        with pytest.raises(ConflictError):
            judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)

    def test_stale_pending_submission_does_not_block(
        self, session, open_problem, submission_student
    ):
        # Bài pending quá PENDING_TTL (worker chết) không được khoá sinh viên mãi mãi.
        stale = make_submission(session, open_problem, submission_student, status="pending")
        stale.submitted_datetime = now_utc() - judge_service.PENDING_TTL - timedelta(minutes=1)
        session.commit()

        submission = judge_service.submit(session, *_ids(open_problem), PY_CODE, submission_student)
        assert submission.submission_id != stale.submission_id


# -------------------------------------------------------------------------- run
@pytest.fixture
def fake_judge(monkeypatch):
    calls: list[list] = []

    def run_judge(problem, data, testcases, timeout, *args, **kwargs):
        calls.append(list(testcases))
        return [(_accepted(), "accepted", [0, 1]) for _ in testcases]

    monkeypatch.setattr(judge_service, "_run_judge", run_judge)
    monkeypatch.setattr(config, "JUDGE_BATCH_TESTCASES", False)
    return calls


class TestRun:
    def test_only_sample_testcases_are_sent_and_no_submission_is_created(
        self, session, open_problem, submission_student, fake_judge
    ):
        response = judge_service.run(session, *_ids(open_problem), PY_CODE, submission_student)

        assert len(fake_judge) == 1
        assert [tc.is_sample for tc in fake_judge[0]] == [True, True]
        assert response.status == "accepted"
        assert len(response.cases) == 2
        assert session.exec(select(Submission)).all() == []

    def test_skipped_sample_without_judge0_result_is_returned(
        self, session, open_problem, submission_student, monkeypatch
    ):
        """Chạy chung: test mẫu sau test bị TLE là ``skipped`` (không có kết quả Judge0)."""
        tle = Judge0Result(
            token="t", status_id=5, stdout=None, stderr=None,
            compile_output=None, message="Time Limit Exceeded", time=None, memory=None,
        )
        monkeypatch.setattr(
            judge_service, "_judge_testcases",
            lambda *args, **kwargs: [(tle, "time_limit_exceeded", None), (None, "skipped", None)],
        )

        response = judge_service.run(session, *_ids(open_problem), PY_CODE, submission_student)

        assert [case.status for case in response.cases] == ["time_limit_exceeded", "skipped"]
        assert response.cases[1].stderr is None
        assert response.cases[1].time is None

    def test_problem_without_samples_cannot_run(
        self, session, submission_problem, submission_course, submission_student, fake_judge
    ):
        submission_problem.start_datetime = now_utc() - timedelta(days=1)
        make_testcase(session, submission_problem, is_sample=False)
        make_enrollment(session, submission_course, submission_student)
        session.commit()

        with pytest.raises(ConflictError):
            judge_service.run(session, *_ids(submission_problem), PY_CODE, submission_student)
        assert fake_judge == []

    def test_problem_not_open_yet_cannot_run(
        self, session, open_problem, submission_student, fake_judge
    ):
        open_problem.start_datetime = now_utc() + timedelta(hours=1)
        session.commit()

        with pytest.raises(NotFoundError):
            judge_service.run(session, *_ids(open_problem), PY_CODE, submission_student)
        assert fake_judge == []

    def test_one_run_per_student_at_a_time(self):
        with judge_service._run_slot("SV001"):
            with pytest.raises(ConflictError), judge_service._run_slot("SV001"):
                pass
            with judge_service._run_slot("SV002"):  # sinh viên khác vẫn chạy được
                pass
        with judge_service._run_slot("SV001"):  # xong lượt trước thì chạy tiếp được
            pass


# ---------------------------------------------------------------- grading_queue
class TestGradingQueue:
    def test_start_recovers_only_unfinished_submissions(
        self, monkeypatch, engine, session, submission_problem, submission_student
    ):
        pending = make_submission(session, submission_problem, submission_student, status="pending")
        processing = make_submission(
            session, submission_problem, submission_student, status="processing"
        )
        make_submission(session, submission_problem, submission_student, status="accepted")
        make_submission(session, submission_problem, submission_student, status="compile_error")
        session.commit()
        queued: list[int] = []
        monkeypatch.setattr(grading_queue, "engine", engine)
        monkeypatch.setattr(grading_queue, "enqueue", queued.append)

        grading_queue.start()

        assert sorted(queued) == sorted([pending.submission_id, processing.submission_id])

    def test_start_survives_database_errors(self, monkeypatch):
        class BrokenSession:
            def __init__(self, *args, **kwargs):
                raise RuntimeError("DB chưa sẵn sàng")

        queued: list[int] = []
        monkeypatch.setattr(grading_queue, "Session", BrokenSession)
        monkeypatch.setattr(grading_queue, "enqueue", queued.append)

        grading_queue.start()  # không được làm backend khởi động thất bại

        assert queued == []

    def test_enqueue_with_delay_schedules_a_timer(self, monkeypatch):
        submitted: list[int] = []
        timers: list[tuple] = []

        class FakeTimer:
            def __init__(self, delay, function, args):
                timers.append((delay, function, args))
                self.daemon = False

            def start(self):
                assert self.daemon, "timer phải là daemon để không giữ process khi tắt"

        class FakeExecutor:
            def submit(self, function, submission_id):
                submitted.append(submission_id)

        monkeypatch.setattr(grading_queue.threading, "Timer", FakeTimer)
        monkeypatch.setattr(grading_queue, "_get_executor", lambda: FakeExecutor())

        grading_queue.enqueue(7, delay_seconds=30)
        assert submitted == []
        delay, function, args = timers[0]
        assert delay == 30

        function(*args)  # hết giờ hẹn: bài được đưa vào executor
        assert submitted == [7]

    def test_grade_swallows_unexpected_errors(self, monkeypatch, caplog):
        def boom(submission_id):
            raise RuntimeError("lỗi bất ngờ")

        monkeypatch.setattr(judge_service, "grade_submission", boom)

        grading_queue._grade(42)  # thread của executor không được chết vì một bài lỗi

        assert "submission_id=42" in caplog.text

    def test_executor_is_created_once(self, monkeypatch):
        monkeypatch.setattr(grading_queue, "_executor", None)

        first = grading_queue._get_executor()
        try:
            assert grading_queue._get_executor() is first
        finally:
            first.shutdown(wait=False)
