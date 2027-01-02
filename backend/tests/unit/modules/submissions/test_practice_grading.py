"""Chấm bài luyện tập (bài ngân hàng, ``Problem.lesson_id`` rỗng) dùng chung máy chấm với lớp học.

- Hàng đợi: executor riêng, hẹn lại và khởi động lại giữ đúng hàng đợi, dừng cả hai.
- Chạy thử: semaphore riêng, vẫn một lượt mỗi sinh viên.
- ``record_accepted``: gọi sau khi kết quả đã commit, lỗi không ảnh hưởng kết quả.
- Hạn chờ tính theo ``queued_at``; ``submitted_datetime`` không đổi khi chấm lại.
"""

import logging
import threading
from datetime import timedelta

import pytest
from sqlmodel import Session, select

from app.core import config
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import as_utc, now_utc
from app.models.entities import Problem, Submission
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import Judge0Error
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.support.fixtures.builders import (
    make_enrollment,
    make_problem,
    make_submission,
    make_testcase,
)

pytest_plugins = ("tests.support.fixtures.submission_fixtures",)

PY_CODE = CodeRequest(language="python", code="def two_sum(nums, target):\n    return [0, 1]\n")
WAIT_SECONDS = 5


@pytest.fixture
def bank_problem(session: Session):
    """Bài ngân hàng: 1 testcase mẫu + 1 ẩn."""
    problem = make_problem(session, title="Bank Two Sum", total_number_testcase=2)
    make_testcase(session, problem, is_sample=True)
    make_testcase(session, problem, is_sample=False)
    session.commit()
    return problem


@pytest.fixture
def class_problem(session: Session, submission_problem, submission_course, submission_student):
    """Bài trong buổi học đang mở, 1 testcase mẫu, sinh viên đã ghi danh."""
    submission_problem.start_datetime = now_utc() - timedelta(days=1)
    submission_problem.end_datetime = now_utc() + timedelta(days=1)
    submission_problem.total_number_testcase = 1
    make_testcase(session, submission_problem, is_sample=True)
    make_enrollment(session, submission_course, submission_student)
    session.commit()
    return submission_problem


@pytest.fixture
def enqueued(monkeypatch, engine):
    """Ghi lại mọi lượt enqueue ``(args, kwargs)`` thay vì chấm nền."""
    monkeypatch.setattr(judge_service, "engine", engine)
    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(grading_queue, "enqueue", lambda *a, **k: calls.append((a, k)))
    return calls


@pytest.fixture
def recorded(monkeypatch):
    calls: list[tuple] = []
    monkeypatch.setattr(
        judge_service.progress, "record_accepted", lambda *args: calls.append(args)
    )
    return calls


@pytest.fixture
def queues(monkeypatch):
    """Hai executor thật, mỗi bên một worker, tự dọn sau test."""
    monkeypatch.setattr(config, "GRADING_WORKERS", 1)
    monkeypatch.setattr(config, "PRACTICE_GRADING_WORKERS", 1)
    monkeypatch.setattr(grading_queue, "_executor", None)
    monkeypatch.setattr(grading_queue, "_practice_executor", None)
    yield
    grading_queue.stop()


def _row(session: Session, submission_id: int) -> Submission:
    session.expire_all()
    return session.get(Submission, submission_id)


def _judge_returns(monkeypatch, *statuses):
    monkeypatch.setattr(
        judge_service, "_grade_in_chunks", lambda *a, **k: [(None, s, None) for s in statuses]
    )


def _judge_raises(monkeypatch, error: Exception):
    def grade(*args, **kwargs):
        raise error

    monkeypatch.setattr(judge_service, "_grade_in_chunks", grade)


# --------------------------------------------------------------------- hàng đợi
class TestSeparateQueues:
    @pytest.mark.parametrize("blocked_practice", [False, True])
    def test_a_blocked_queue_does_not_delay_the_other(
        self, queues, monkeypatch, blocked_practice
    ):
        started, release, other_done = threading.Event(), threading.Event(), threading.Event()

        def grade(submission_id, practice=False):
            if submission_id == 1:
                started.set()
                release.wait(WAIT_SECONDS)
            else:
                other_done.set()

        monkeypatch.setattr(judge_service, "grade_submission", grade)
        try:
            grading_queue.enqueue(1, practice=blocked_practice)
            assert started.wait(WAIT_SECONDS)
            grading_queue.enqueue(2, practice=not blocked_practice)
            assert other_done.wait(WAIT_SECONDS)
        finally:
            release.set()

    def test_worker_passes_practice_only_for_practice_submissions(self, queues, monkeypatch):
        calls: list[tuple[tuple, dict]] = []
        monkeypatch.setattr(
            judge_service, "grade_submission", lambda *a, **k: calls.append((a, k))
        )

        grading_queue._grade(1)
        grading_queue._grade(2, True)

        assert calls == [((1,), {}), ((2,), {"practice": True})]

    @pytest.mark.parametrize("practice", [False, True])
    def test_delayed_enqueue_keeps_its_queue(self, monkeypatch, practice):
        timers: list[tuple] = []
        submitted: list[tuple[str, int]] = []

        class FakeTimer:
            def __init__(self, delay, function, args):
                timers.append((delay, function, args))

            def start(self):
                assert self.daemon

        class FakeExecutor:
            def __init__(self, name):
                self.name = name

            def submit(self, function, submission_id, *args):
                submitted.append((self.name, submission_id))

        monkeypatch.setattr(grading_queue.threading, "Timer", FakeTimer)
        monkeypatch.setattr(grading_queue, "_get_executor", lambda: FakeExecutor("class"))
        monkeypatch.setattr(
            grading_queue, "_get_practice_executor", lambda: FakeExecutor("practice")
        )

        grading_queue.enqueue(7, 30, practice=practice)
        assert submitted == []
        delay, function, args = timers[0]
        function(*args)

        assert delay == 30
        assert submitted == [("practice" if practice else "class", 7)]

    def test_start_sends_unfinished_submissions_to_their_own_queue(
        self, queues, enqueued, engine, session, monkeypatch,
        class_problem, bank_problem, submission_student,
    ):
        monkeypatch.setattr(grading_queue, "engine", engine)
        ids = {
            (problem.problem_id, status): make_submission(
                session, problem, submission_student, status=status
            ).submission_id
            for problem in (class_problem, bank_problem)
            for status in ("pending", "processing", "accepted", "internal_error")
        }
        session.commit()

        grading_queue.start()

        by_id = {args[0]: kwargs for args, kwargs in enqueued}
        assert len(enqueued) == 4
        assert by_id == {
            ids[class_problem.problem_id, "pending"]: {},
            ids[class_problem.problem_id, "processing"]: {},
            ids[bank_problem.problem_id, "pending"]: {"practice": True},
            ids[bank_problem.problem_id, "processing"]: {"practice": True},
        }

    def test_stop_shuts_down_both_queues(self, queues):
        executors = [grading_queue._get_executor(), grading_queue._get_practice_executor()]

        grading_queue.stop()

        for executor in executors:
            with pytest.raises(RuntimeError):
                executor.submit(print)

    def test_stop_before_any_queue_exists(self, queues):
        grading_queue.stop()

    @pytest.mark.parametrize("practice", [False, True])
    def test_timer_firing_after_stop_does_not_grade_or_raise(
        self, queues, monkeypatch, caplog, practice
    ):
        """Bài vẫn ``pending`` trong DB nên lần khởi động sau tự chấm lại."""
        graded: list[int] = []
        monkeypatch.setattr(judge_service, "grade_submission", lambda *a, **k: graded.append(a))
        grading_queue._get_executor()
        grading_queue._get_practice_executor()
        grading_queue.stop()

        with caplog.at_level(logging.WARNING, logger=grading_queue.logger.name):
            grading_queue._enqueue_after_delay(9, practice)

        assert graded == []
        assert "submission_id=9" in caplog.text


# ---------------------------------------------------------------- hẹn chấm lại
class TestRescheduleKeepsQueue:
    @pytest.fixture(params=[False, True], ids=["class", "practice"])
    def practice(self, request):
        return request.param

    @pytest.fixture
    def make_pending(self, session, practice, class_problem, bank_problem, submission_student):
        def make(**overrides):
            fields = {"status": "pending", "queued_at": now_utc(), **overrides}
            submission = make_submission(
                session, bank_problem if practice else class_problem, submission_student, **fields
            )
            session.commit()
            return submission.submission_id

        return make

    def _grade(self, submission_id, practice):
        if practice:
            judge_service.grade_submission(submission_id, practice=True)
        else:
            judge_service.grade_submission(submission_id)

    def _assert_rescheduled(self, enqueued, submission_id, practice):
        assert len(enqueued) == 1
        args, kwargs = enqueued[0]
        assert args[0] == submission_id
        assert args[1] > 0
        assert kwargs == ({"practice": True} if practice else {})

    def test_when_judge0_is_down(self, session, enqueued, monkeypatch, practice, make_pending):
        submission_id = make_pending()
        _judge_raises(monkeypatch, Judge0Error("down"))

        self._grade(submission_id, practice)

        self._assert_rescheduled(enqueued, submission_id, practice)
        row = _row(session, submission_id)
        assert (row.status, row.total_testcases) == ("pending", None)

    def test_when_another_worker_holds_the_lease(self, enqueued, practice, make_pending):
        submission_id = make_pending(status="processing", grading_claimed_at=now_utc())

        self._grade(submission_id, practice)

        self._assert_rescheduled(enqueued, submission_id, practice)

    def test_when_the_submission_cannot_be_read(
        self, enqueued, monkeypatch, practice, make_pending
    ):
        submission_id = make_pending()

        class FlakySession(judge_service.Session):
            def get(self, *args, **kwargs):
                raise RuntimeError("db down")

        monkeypatch.setattr(judge_service, "Session", FlakySession)

        self._grade(submission_id, practice)

        self._assert_rescheduled(enqueued, submission_id, practice)


# --------------------------------------------------------------------- chạy thử
class TestRunSlots:
    @pytest.fixture(autouse=True)
    def one_slot_each(self, monkeypatch):
        monkeypatch.setattr(judge_service, "_run_slots", threading.BoundedSemaphore(1))
        monkeypatch.setattr(judge_service, "_practice_run_slots", threading.BoundedSemaphore(1))

    @pytest.mark.parametrize("full_practice", [False, True])
    def test_full_pool_does_not_make_the_other_busy(self, full_practice):
        with judge_service._run_slot("SV001", practice=full_practice):
            with (
                pytest.raises(judge_service.JudgeBusyError),
                judge_service._run_slot("SV002", practice=full_practice),
            ):
                pass
            with judge_service._run_slot("SV002", practice=not full_practice):
                pass
        with judge_service._run_slot("SV002", practice=full_practice):  # lượt đã được trả lại
            pass

    def test_one_run_per_student_across_class_and_practice(self):
        with judge_service._run_slot("SV001", practice=True):
            with pytest.raises(ConflictError), judge_service._run_slot("SV001"):
                pass
            with judge_service._run_slot("SV002"):  # lượt bị từ chối không giữ chỗ trên lớp
                pass

    @pytest.mark.parametrize("practice", [False, True])
    def test_run_problem_uses_the_requested_pool(
        self, session, monkeypatch, bank_problem, submission_student, practice
    ):
        free: list[tuple[bool, bool]] = []

        def judge(problem, data, testcases, timeout):
            pools = (judge_service._run_slots, judge_service._practice_run_slots)
            taken = [pool.acquire(blocking=False) for pool in pools]
            for pool, ok in zip(pools, taken, strict=True):
                if ok:
                    pool.release()
            free.append(tuple(taken))
            return [(None, "accepted", [0, 1]) for _ in testcases]

        monkeypatch.setattr(judge_service, "_judge_testcases", judge)

        response = judge_service.run_problem(
            session, bank_problem, PY_CODE, submission_student.user_id, practice=practice
        )

        assert free == [(practice, not practice)]
        assert response.status == "accepted"
        assert len(response.cases) == 1  # chỉ testcase mẫu

    def _run_in_class(self, session, problem, student):
        return judge_service.run(
            session, "CS101", problem.lesson_id, problem.problem_id, PY_CODE, student
        )

    def test_class_run_ignores_a_full_practice_pool(
        self, session, monkeypatch, class_problem, submission_student
    ):
        monkeypatch.setattr(
            judge_service, "_judge_testcases", lambda *a: [(None, "accepted", [0, 1])]
        )
        assert judge_service._practice_run_slots.acquire(blocking=False)

        response = self._run_in_class(session, class_problem, submission_student)

        assert response.status == "accepted"

    def test_class_run_is_busy_when_the_class_pool_is_full(
        self, session, monkeypatch, class_problem, submission_student
    ):
        def must_not_run(*args):
            raise AssertionError("hết lượt thì không được gửi lên Judge0")

        monkeypatch.setattr(judge_service, "_judge_testcases", must_not_run)
        assert judge_service._run_slots.acquire(blocking=False)

        with pytest.raises(judge_service.JudgeBusyError):
            self._run_in_class(session, class_problem, submission_student)

    @pytest.mark.parametrize("practice", [False, True])
    def test_slot_is_returned_when_judge0_fails(
        self, session, monkeypatch, bank_problem, submission_student, practice
    ):
        user_id = submission_student.user_id

        def down(*args):
            raise Judge0Error("down")

        def run():
            problem = session.get(Problem, problem_id)
            return judge_service.run_problem(session, problem, PY_CODE, user_id, practice=practice)

        problem_id = bank_problem.problem_id
        monkeypatch.setattr(judge_service, "_judge_testcases", down)
        with pytest.raises(Judge0Error, match="down"):
            run()

        monkeypatch.setattr(
            judge_service, "_judge_testcases", lambda *a: [(None, "accepted", [0, 1])]
        )
        assert run().status == "accepted"

    def test_run_problem_without_samples(self, session, submission_student):
        problem = make_problem(session, title="Empty")
        session.commit()

        with pytest.raises(ConflictError):
            judge_service.run_problem(
                session, problem, PY_CODE, submission_student.user_id, practice=True
            )


# -------------------------------------------------------------- record_accepted
class TestProgressHook:
    @pytest.fixture(params=["class", "practice"])
    def pending_id(self, request, session, class_problem, bank_problem, submission_student):
        submission = make_submission(
            session,
            bank_problem if request.param == "practice" else class_problem,
            submission_student,
            status="pending",
        )
        session.commit()
        return submission.submission_id

    def test_called_after_the_result_is_committed(
        self, engine, enqueued, monkeypatch, pending_id
    ):
        seen: list[tuple] = []

        def record(submission_id, bind):
            with Session(bind) as other:
                row = other.get(Submission, submission_id)
                seen.append((submission_id, bind, row.status, row.grading_claimed_at))

        monkeypatch.setattr(judge_service.progress, "record_accepted", record)
        _judge_returns(monkeypatch, "accepted")
        monkeypatch.setattr(judge_service, "_testcase_results", lambda *a: [])

        judge_service.grade_submission(pending_id)

        assert seen == [(pending_id, engine, "accepted", None)]

    @pytest.mark.parametrize("status", ["wrong_answer", "compile_error", "internal_error"])
    def test_not_called_when_not_accepted(
        self, session, enqueued, recorded, monkeypatch, pending_id, status
    ):
        _judge_returns(monkeypatch, status)
        monkeypatch.setattr(judge_service, "_testcase_results", lambda *a: [])

        judge_service.grade_submission(pending_id)

        assert _row(session, pending_id).status == status
        assert recorded == []

    def test_not_called_when_judge0_is_down(self, enqueued, recorded, monkeypatch, pending_id):
        _judge_raises(monkeypatch, Judge0Error("down"))
        judge_service.grade_submission(pending_id)
        assert recorded == []

    def test_not_called_when_the_lease_was_lost(
        self, engine, session, enqueued, recorded, monkeypatch, pending_id
    ):
        def grade(*args, **kwargs):
            with Session(engine) as other:
                row = other.get(Submission, pending_id)
                row.grading_claimed_at = now_utc() + timedelta(seconds=30)
                other.add(row)
                other.commit()
            return [(None, "accepted", None)]

        monkeypatch.setattr(judge_service, "_grade_in_chunks", grade)
        monkeypatch.setattr(judge_service, "_testcase_results", lambda *a: [])

        judge_service.grade_submission(pending_id)

        assert _row(session, pending_id).status == "processing"
        assert recorded == []

    def test_failure_keeps_the_saved_result(
        self, session, enqueued, monkeypatch, caplog, pending_id
    ):
        def boom(*args):
            raise RuntimeError("tiến độ lỗi")

        monkeypatch.setattr(judge_service.progress, "record_accepted", boom)
        _judge_returns(monkeypatch, "accepted")
        monkeypatch.setattr(judge_service, "_testcase_results", lambda *a: [])

        judge_service.grade_submission(pending_id)  # không được raise

        row = _row(session, pending_id)
        assert (row.status, row.passed_count, row.grading_claimed_at) == ("accepted", 1, None)
        assert enqueued == []
        assert f"submission_id={pending_id}" in caplog.text


# ------------------------------------------------------------ nộp và chấm lại
class TestCreateSubmission:
    def test_adds_a_pending_row_without_committing_or_enqueueing(
        self, session, enqueued, bank_problem, submission_student
    ):
        submission = judge_service.create_submission(
            session, bank_problem, PY_CODE, submission_student.user_id
        )

        assert submission.submission_id is not None
        assert submission.status == "pending"
        assert submission.queued_at == submission.submitted_datetime
        assert enqueued == []
        session.rollback()
        assert session.exec(select(Submission)).all() == []

    def test_does_not_check_for_active_submissions(
        self, session, bank_problem, submission_student
    ):
        for _ in range(2):
            judge_service.create_submission(
                session, bank_problem, PY_CODE, submission_student.user_id
            )
        assert len(session.exec(select(Submission)).all()) == 2

    def test_problem_without_testcases(self, session, submission_student):
        problem = make_problem(session, title="Empty")
        with pytest.raises(ConflictError):
            judge_service.create_submission(session, problem, PY_CODE, submission_student.user_id)
        assert session.exec(select(Submission)).all() == []

    def test_unsupported_language(self, session, submission_student):
        problem = make_problem(
            session,
            title="Any",
            total_number_testcase=1,
            signature={
                "function_name": "two_sum",
                "params": [{"name": "data", "type": "any"}],
                "return_type": "int",
            },
        )
        java = CodeRequest(language="java", code="class Solution {}")
        with pytest.raises(judge_service.UnsupportedLanguageError):
            judge_service.create_submission(session, problem, java, submission_student.user_id)
        assert session.exec(select(Submission)).all() == []


class TestClassSubmit:
    def _submit(self, session, problem, student, data=PY_CODE):
        return judge_service.submit(
            session, "CS101", problem.lesson_id, problem.problem_id, data, student
        )

    def test_sets_queued_at(self, session, class_problem, submission_student):
        submission = self._submit(session, class_problem, submission_student)
        assert submission.queued_at == submission.submitted_datetime

    @pytest.mark.parametrize("status", ["pending", "processing"])
    def test_requeued_old_submission_does_not_block(
        self, session, class_problem, submission_student, status
    ):
        """Giảng viên chấm lại bài cũ không được làm sinh viên lỡ hạn nộp bài mới."""
        old = make_submission(
            session, class_problem, submission_student, status="internal_error"
        )
        judge_service.requeue_submission(session, old)
        old.status = status
        session.commit()
        assert self._submit(session, class_problem, submission_student).status == "pending"

    @pytest.mark.parametrize("has_queued_at", [True, False])
    def test_recently_submitted_submission_blocks(
        self, session, class_problem, submission_student, has_queued_at
    ):
        now = now_utc()
        make_submission(
            session, class_problem, submission_student, status="pending",
            submitted_datetime=now, queued_at=now if has_queued_at else None,
        )
        session.commit()
        with pytest.raises(ConflictError, match="đang được chấm"):
            self._submit(session, class_problem, submission_student)

    def test_stale_submission_does_not_block(self, session, class_problem, submission_student):
        stale = now_utc() - judge_service.PENDING_TTL - timedelta(minutes=1)
        make_submission(
            session, class_problem, submission_student, status="pending",
            submitted_datetime=stale, queued_at=stale,
        )
        session.commit()
        assert self._submit(session, class_problem, submission_student).status == "pending"

    def test_language_error_still_wins_over_active_submission(
        self, session, class_problem, submission_student
    ):
        """Thứ tự kiểm tra trên lớp không đổi: ngôn ngữ trước, đang chấm sau."""
        class_problem.signature = {
            "function_name": "two_sum",
            "params": [{"name": "data", "type": "any"}],
            "return_type": "int",
        }
        make_submission(
            session, class_problem, submission_student, status="pending",
            submitted_datetime=now_utc(),
        )
        session.commit()
        java = CodeRequest(language="java", code="class Solution {}")
        with pytest.raises(judge_service.UnsupportedLanguageError):
            self._submit(session, class_problem, submission_student, java)


class TestRequeue:
    def test_resets_result_without_committing_or_enqueueing(
        self, session, enqueued, bank_problem, submission_student
    ):
        submission = make_submission(
            session, bank_problem, submission_student, status="wrong_answer", passed_count=1,
            compile_output="x", judge_tokens=["t"], total_testcases=5,
            testcase_results=[{"testcase_id": 1, "status": "accepted", "time": 0.1}],
            grading_claimed_at=now_utc(),
        )
        session.commit()
        submitted = submission.submitted_datetime
        before = now_utc()

        judge_service.requeue_submission(session, submission)

        assert (submission.status, submission.passed_count) == ("pending", 0)
        assert submission.compile_output is None
        assert submission.judge_tokens is None
        assert submission.testcase_results is None
        assert submission.total_testcases is None
        assert submission.grading_claimed_at is None
        assert before <= as_utc(submission.queued_at) <= now_utc()
        assert submission.submitted_datetime == submitted
        assert enqueued == []
        session.rollback()
        assert _row(session, submission.submission_id).status == "wrong_answer"

    def test_teacher_regrade_of_old_submission_survives_judge0_outage(
        self, session, enqueued, monkeypatch, class_problem, submission_student,
        submission_teacher,
    ):
        """Bài nộp từ lâu, chấm lại đúng lúc Judge0 lỗi: chờ thử lại chứ không hỏng ngay."""
        submission = make_submission(
            session, class_problem, submission_student, status="internal_error",
            submitted_datetime=now_utc() - timedelta(days=1),
        )
        session.commit()
        submission_id, submitted = submission.submission_id, submission.submitted_datetime

        judge_service.regrade(session, submission_id, submission_teacher)
        assert enqueued == [((submission_id,), {})]
        _judge_raises(monkeypatch, Judge0Error("down"))
        judge_service.grade_submission(submission_id)

        row = _row(session, submission_id)
        assert row.status == "pending"
        assert row.submitted_datetime == submitted

    @pytest.mark.parametrize("queued_at_set", [True, False])
    def test_gives_up_when_waiting_longer_than_ttl(
        self, session, enqueued, monkeypatch, bank_problem, submission_student, queued_at_set
    ):
        old = now_utc() - judge_service.PENDING_TTL - timedelta(minutes=1)
        submission = make_submission(
            session, bank_problem, submission_student, status="pending",
            submitted_datetime=old, queued_at=old if queued_at_set else None,
        )
        session.commit()
        _judge_raises(monkeypatch, Judge0Error("down"))

        judge_service.grade_submission(submission.submission_id, practice=True)

        assert _row(session, submission.submission_id).status == "internal_error"
        assert enqueued == []


# ------------------------------------------------------------- tổng số testcase
class TestTotalTestcases:
    def test_result_keeps_the_total_from_grading_time(
        self, session, enqueued, recorded, monkeypatch, bank_problem, submission_student
    ):
        submission = make_submission(session, bank_problem, submission_student, status="pending")
        session.commit()
        _judge_returns(monkeypatch, "accepted", "accepted")
        judge_service.grade_submission(submission.submission_id, practice=True)
        make_testcase(session, bank_problem)
        session.commit()

        result = judge_service.get_result(session, submission.submission_id, submission_student)

        assert (result.status, result.passed_count, result.total_testcases) == ("accepted", 2, 2)

    @pytest.mark.parametrize("status", ["wrong_answer", "compile_error"])
    def test_total_is_stored_for_failed_results(
        self, session, enqueued, monkeypatch, bank_problem, submission_student, status
    ):
        submission = make_submission(session, bank_problem, submission_student, status="pending")
        session.commit()
        _judge_returns(monkeypatch, status, status)

        judge_service.grade_submission(submission.submission_id, practice=True)

        row = _row(session, submission.submission_id)
        assert (row.status, row.total_testcases) == (status, 2)

    @pytest.mark.parametrize(
        "error", [RuntimeError("boom"), Judge0Error("down")], ids=["unexpected", "judge0-past-ttl"]
    )
    def test_total_is_stored_for_internal_errors(
        self, session, enqueued, monkeypatch, bank_problem, submission_student, error
    ):
        submission = make_submission(
            session, bank_problem, submission_student, status="pending",
            queued_at=now_utc() - judge_service.PENDING_TTL - timedelta(minutes=1),
        )
        session.commit()
        _judge_raises(monkeypatch, error)

        judge_service.grade_submission(submission.submission_id, practice=True)

        row = _row(session, submission.submission_id)
        assert (row.status, row.total_testcases) == ("internal_error", 2)

    def test_old_submission_counts_current_testcases(
        self, session, bank_problem, submission_student
    ):
        submission = make_submission(session, bank_problem, submission_student)
        make_testcase(session, bank_problem)
        session.commit()

        result = judge_service.get_result(session, submission.submission_id, submission_student)

        assert result.total_testcases == 3
