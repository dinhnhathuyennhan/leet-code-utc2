"""PostgreSQL-only: các tình huống chạy đồng thời của bài kiểm tra.

SQLite bỏ qua ``FOR UPDATE`` nên chỉ tái hiện được trên PostgreSQL thật. Mỗi test chen một
request thứ hai vào đúng khe hở giữa bước kiểm tra và bước ghi của request đầu.
"""

import contextlib
import os
import threading
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import event
from sqlmodel import Session, select

from app.core.database import engine
from app.core.dependencies import Role
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import now_utc
from app.models import Course, Exam, ExamAllowance, ExamAttempt, ExamDraft, Problem, Submission, User
from app.modules.exams import service as exam_service
from app.modules.exams.schemas import DraftItem, ExamAllowanceRequest
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_problem,
    make_testcase,
    make_user,
)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1",
    reason="PostgreSQL integration tests require RUN_POSTGRES_TESTS=1",
)

# Đủ để request chen vào chạy xong nếu không bị khoá; bị khoá thì bỏ chờ và đi tiếp
GAP_SECONDS = 2


@pytest.fixture
def exam_ids():
    with Session(engine) as session:
        teacher = make_user(session, str(uuid.uuid4()), Role.TEACHER)
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        course = make_course(session, teacher, f"PG{uuid.uuid4().hex[:10]}")
        make_enrollment(session, course, student)
        now = now_utc()
        exam = Exam(
            course_id=course.course_id, title="Đồng thời", duration_minutes=30,
            open_at=now - timedelta(hours=1), close_at=now + timedelta(hours=1),
            max_attempts=3, created_at=now,
        )
        session.add(exam)
        bank = make_problem(session, title="Bank", total_number_testcase=1)
        make_testcase(session, bank, is_sample=True)
        session.flush()
        ids = {
            "teacher": teacher.user_id, "student": student.user_id,
            "course": course.course_id, "exam": exam.exam_id, "bank": bank.problem_id,
        }
        session.commit()
    with Session(engine) as session:
        exam_service.add_bank_problems(
            session, ids["course"], ids["exam"], [ids["bank"]], session.get(User, ids["teacher"])
        )
    return ids


def _start(ids):
    with Session(engine) as session:
        return exam_service.start_attempt(
            session, ids["course"], ids["exam"], session.get(User, ids["student"])
        )


class _Background(threading.Thread):
    def __init__(self, action):
        super().__init__(daemon=True)
        self.action, self.result, self.error = action, None, None

    def run(self):
        try:
            self.result = self.action()
        except Exception as exc:
            self.error = exc


def _problem_ids(exam_id):
    with Session(engine) as session:
        return set(session.exec(select(Problem.problem_id).where(Problem.exam_id == exam_id)).all())


def test_concurrent_first_drafts_do_not_collide(exam_ids):
    started = _start(exam_ids)
    attempt_id, problem_id = started.attempt.attempt_id, started.problems[0].id
    barrier = threading.Barrier(2)

    def meet_after_reading(conn, cursor, statement, parameters, context, executemany):
        # Cả hai cùng đọc xong "chưa có bản nháp" rồi mới được ghi
        if statement.startswith("SELECT") and "FROM exam_draft" in statement:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait(timeout=GAP_SECONDS)

    def save(code):
        with Session(engine) as session:
            exam_service.save_drafts(
                session, attempt_id,
                [DraftItem(problem_id=problem_id, language="python", code=code)],
                session.get(User, exam_ids["student"]),
            )

    threads = [_Background(lambda code=code: save(code)) for code in ("a = 1", "b = 2")]
    event.listen(engine, "after_cursor_execute", meet_after_reading)
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
    finally:
        event.remove(engine, "after_cursor_execute", meet_after_reading)
    assert [thread.error for thread in threads] == [None, None]
    with Session(engine) as session:
        assert len(session.exec(select(ExamDraft).where(ExamDraft.attempt_id == attempt_id)).all()) == 1


def test_second_start_in_the_gap_does_not_create_two_attempts(exam_ids):
    other = _Background(lambda: _start(exam_ids))

    def start_other_before_count(conn, cursor, statement, parameters, context, executemany):
        # Khe hở giữa bước tìm lượt dở và bước đếm số lượt đã dùng
        if other.ident is None and "count(" in statement and "exam_attempt" in statement:
            other.start()
            other.join(GAP_SECONDS)

    event.listen(engine, "before_cursor_execute", start_other_before_count)
    first_error = None
    try:
        _start(exam_ids)
    except ConflictError as exc:
        first_error = exc
    finally:
        event.remove(engine, "before_cursor_execute", start_other_before_count)
    other.join(30)

    with Session(engine) as session:
        attempts = session.exec(
            select(ExamAttempt).where(ExamAttempt.exam_id == exam_ids["exam"])
        ).all()
    assert len(attempts) == 1
    assert sum(error is not None for error in (first_error, other.error)) == 1
    assert isinstance(first_error or other.error, ConflictError)


def test_start_waits_for_problem_change(exam_ids, monkeypatch):
    student = _Background(lambda: _start(exam_ids))
    original = exam_service.problem_service.load_copy_sources

    def start_while_copying(session, problem_ids):
        # Khe hở giữa bước kiểm tra "chưa có lượt" và bước ghi đề mới
        student.start()
        student.join(GAP_SECONDS)
        return original(session, problem_ids)

    monkeypatch.setattr(exam_service.problem_service, "load_copy_sources", start_while_copying)
    with Session(engine) as session:
        exam_service.add_bank_problems(
            session, exam_ids["course"], exam_ids["exam"], [exam_ids["bank"]],
            session.get(User, exam_ids["teacher"]),
        )
    student.join(30)
    assert student.error is None
    assert {p.id for p in student.result.problems} == _problem_ids(exam_ids["exam"])


def test_start_waits_for_course_deletion(exam_ids, monkeypatch):
    from app.modules.courses import service as course_service

    student = _Background(lambda: _start(exam_ids))
    original = course_service._count_submissions

    def start_while_deleting(session, problem_ids):
        student.start()
        student.join(GAP_SECONDS)
        return original(session, problem_ids)

    monkeypatch.setattr(course_service, "_count_submissions", start_while_deleting)
    with Session(engine) as session:
        course_service.delete_course(
            exam_ids["course"], session, session.get(User, exam_ids["teacher"])
        )
    student.join(30)
    # Lớp đã xoá: sinh viên không được nhận một lượt rồi bị xoá mất
    assert student.result is None and student.error is not None
    with Session(engine) as session:
        assert session.get(Course, exam_ids["course"]) is None


def test_concurrent_grants_are_both_added(exam_ids):
    barrier = threading.Barrier(2)

    def meet_after_reading(conn, cursor, statement, parameters, context, executemany):
        # Cả hai cùng đọc xong số lượt đã cấp rồi mới được ghi
        if statement.startswith("SELECT") and "FROM exam_allowance" in statement:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait(timeout=GAP_SECONDS)

    def grant(count):
        with Session(engine) as session:
            exam_service.grant_attempts(
                session, exam_ids["course"], exam_ids["exam"], str(exam_ids["student"]),
                ExamAllowanceRequest(additional_attempts=count), session.get(User, exam_ids["teacher"]),
            )

    threads = [_Background(lambda count=count: grant(count)) for count in (1, 2)]
    event.listen(engine, "after_cursor_execute", meet_after_reading)
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
    finally:
        event.remove(engine, "after_cursor_execute", meet_after_reading)
    assert [thread.error for thread in threads] == [None, None]
    with Session(engine) as session:
        allowance = session.get(ExamAllowance, (exam_ids["exam"], exam_ids["student"]))
        assert allowance.extra_attempts == 3


def _run_both_after_reading(table, actions):
    """Chạy hai việc song song; cả hai cùng đọc xong ``table`` rồi mới được ghi (nếu không bị khoá)."""
    barrier = threading.Barrier(2)

    def meet_after_reading(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and f"FROM {table}" in statement:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait(timeout=GAP_SECONDS)

    threads = [_Background(action) for action in actions]
    event.listen(engine, "after_cursor_execute", meet_after_reading)
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
    finally:
        event.remove(engine, "after_cursor_execute", meet_after_reading)
    return threads


def test_double_click_submits_problem_once(exam_ids, monkeypatch):
    monkeypatch.setattr(exam_service.grading_queue, "enqueue", lambda *args: None)
    started = _start(exam_ids)
    attempt_id, problem_id = started.attempt.attempt_id, started.problems[0].id

    def submit():
        with Session(engine) as session:
            return exam_service.submit_problem(
                session, attempt_id, problem_id, CodeRequest(language="python", code="a = 1"),
                session.get(User, exam_ids["student"]),
            )

    threads = _run_both_after_reading("submission", [submit, submit])
    errors = [thread.error for thread in threads if thread.error]
    assert len(errors) == 1 and isinstance(errors[0], ConflictError)
    with Session(engine) as session:
        assert len(session.exec(
            select(Submission).where(Submission.exam_attempt_id == attempt_id)
        ).all()) == 1


def test_submit_problem_never_lands_after_attempt_ends(exam_ids, monkeypatch):
    monkeypatch.setattr(exam_service.grading_queue, "enqueue", lambda *args: None)
    started = _start(exam_ids)
    attempt_id, problem_id = started.attempt.attempt_id, started.problems[0].id
    original = exam_service._save_drafts

    def finalize():
        with Session(engine) as session:
            exam_service.finalize_attempt(session, attempt_id, "manual")

    ending = _Background(finalize)

    def end_while_saving(*args, **kwargs):
        # Khe hở sau khi đã kiểm tra lượt còn mở
        ending.start()
        ending.join(GAP_SECONDS)
        return original(*args, **kwargs)

    monkeypatch.setattr(exam_service, "_save_drafts", end_while_saving)
    with Session(engine) as session:
        exam_service.submit_problem(
            session, attempt_id, problem_id, CodeRequest(language="python", code="a = 1"),
            session.get(User, exam_ids["student"]),
        )
    ending.join(30)
    assert ending.error is None
    with Session(engine) as session:
        attempt = session.get(ExamAttempt, attempt_id)
        rows = session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).all()
    # Chốt lượt phải chờ bài nộp riêng lưu xong, và thấy code đó nên không nộp lại
    assert attempt.status == "submitted" and len(rows) == 1
