"""Integration: đề thi không lọt vào khu luyện tập, và bài thi vẫn được tính tiến độ.

Bài của bài kiểm tra có ``lesson_id`` NULL như bài ngân hàng, chỉ khác ``exam_id``. Chỗ nào chỉ
xét ``lesson_id`` sẽ coi đề thi là bài ngân hàng, nên mỗi chỗ đó có một test ở đây.
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import get_session
from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import now_utc
from app.main import app
from app.models import Exam, ExamAttempt, ExamDraft, Problem, ProblemSolve, Submission
from app.modules.exams import service as exam_service
from app.modules.practice import admin_service, progress
from app.modules.problems import service as problem_service
from app.modules.submissions.judge0 import grading_queue
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_lesson,
    make_problem,
    make_stage,
    make_stage_item,
    make_submission,
    make_testcase,
    make_user,
)

CODE = "class Solution:\n    def two_sum(self, nums, target):\n        return [0, 1]\n"


class World:
    def __init__(self, session):
        self.session = session
        self.admin = make_user(session, "AD001", Role.ADMIN)
        self.teacher = make_user(session, "GV001", Role.TEACHER)
        self.student = make_user(session, "6751071001", Role.STUDENT)
        self.course = make_course(session, self.teacher, "EXAM-COURSE")
        make_enrollment(session, self.course, self.student)
        self.bank = make_problem(session, title="Bank", total_number_testcase=2)
        make_testcase(session, self.bank, is_sample=True)
        make_testcase(session, self.bank)
        now = now_utc()
        self.exam = Exam(
            course_id=self.course.course_id, title="Giữa kỳ", duration_minutes=30,
            open_at=now - timedelta(hours=1), close_at=now + timedelta(hours=1), created_at=now,
        )
        session.add(self.exam)
        session.commit()

    def copy(self, *problems) -> Problem:
        """Sao chép bài vào bài kiểm tra như giảng viên làm, trả bản sao cuối."""
        response = exam_service.add_bank_problems(
            self.session, self.course.course_id, self.exam.exam_id,
            [problem.problem_id for problem in problems], self.teacher,
        )
        return self.session.get(Problem, response.problems[-1].id)

    def exam_only(self) -> Problem:
        """Bài tạo thẳng trong bài kiểm tra, không có bài nguồn."""
        problem = make_problem(
            self.session, title="Chỉ có trong đề", exam_id=self.exam.exam_id, total_number_testcase=1
        )
        make_testcase(self.session, problem, is_sample=True)
        self.session.commit()
        return problem

    def start_attempt(self) -> ExamAttempt:
        now = now_utc()
        attempt = ExamAttempt(
            exam_id=self.exam.exam_id, student_id=self.student.user_id, attempt_no=1,
            started_at=now, deadline_at=now + timedelta(minutes=30),
        )
        self.session.add(attempt)
        self.session.commit()
        return attempt


@pytest.fixture
def world(session) -> World:
    return World(session)


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def act_as(user) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


@pytest.fixture
def queued(monkeypatch) -> list[tuple[int, bool]]:
    calls: list[tuple[int, bool]] = []
    monkeypatch.setattr(
        grading_queue, "enqueue",
        lambda submission_id, delay_seconds=0, *, practice=False: calls.append((submission_id, practice)),
    )
    return calls


class TestExamProblemIsNotPracticeProblem:
    def test_student_cannot_open_run_or_submit_it(self, client, session, world, queued):
        """Kể cả khi đã nộp bài này trong lượt thi, vốn là điều kiện mở bài luyện tập."""
        problem = world.exam_only()
        make_submission(session, problem, world.student, status="accepted")
        session.commit()
        act_as(world.student)
        url = f"/practice/problems/{problem.problem_id}"
        body = {"language": "python", "code": CODE}

        assert client.get(url).status_code == 404
        assert client.post(f"{url}/run", json=body).status_code == 404
        assert client.post(f"{url}/submissions", json=body).status_code == 404
        assert queued == []

    def test_exam_submission_is_hidden_from_practice_history(self, client, session, world):
        submission = make_submission(session, world.exam_only(), world.student, status="accepted")
        session.commit()
        act_as(world.student)

        assert client.get("/practice/submissions").json()["total"] == 0
        assert client.get(f"/practice/submissions/{submission.submission_id}").status_code == 404
        assert client.post(
            f"/practice/submissions/{submission.submission_id}/regrade"
        ).status_code == 404

    def test_admin_cannot_add_it_to_a_stage_or_rejudge_it(self, client, session, world, queued):
        problem = world.exam_only()
        stage = make_stage(session, 1, status="draft")
        session.commit()
        act_as(world.admin)

        response = client.put(
            f"/admin/roadmap/stages/{stage.stage_id}/items",
            json={"items": [{"problem_id": problem.problem_id, "section": "practice"}]},
        )
        assert response.status_code == 404
        response = client.post(f"/admin/practice/problems/{problem.problem_id}/rejudge")
        assert response.status_code == 404
        assert queued == []

    def test_health_does_not_count_it(self, session, world):
        before = admin_service.get_health(session)
        world.exam_only()
        assert admin_service.get_health(session) == before


class TestExamGradingQueue:
    def test_recovery_sends_exam_submission_to_the_class_queue(
        self, session, world, queued, engine, monkeypatch
    ):
        monkeypatch.setattr(grading_queue, "engine", engine)
        exam = make_submission(session, world.exam_only(), world.student, status="pending")
        practice = make_submission(session, world.bank, world.student, status="pending")
        session.commit()

        grading_queue.start()

        assert sorted(queued) == [(exam.submission_id, False), (practice.submission_id, True)]


class TestCopyKeepsBankLink:
    def test_bank_problem_copied_into_exam(self, world):
        assert world.copy(world.bank).source_problem_id == world.bank.problem_id

    def test_lesson_copy_copied_into_exam_points_to_the_bank(self, session, world):
        lesson = make_lesson(session, world.course)
        session.commit()
        [lesson_copy] = problem_service.copy_problems_to_lesson(
            session, [world.bank.problem_id], lesson, world.teacher
        )
        session.commit()
        assert world.copy(lesson_copy).source_problem_id == world.bank.problem_id

    def test_exam_only_problem_copied_into_lesson_has_no_source(self, session, world):
        """Nếu trỏ về đề thi thì lời giải sẽ được ghi cho một bài không phải bài ngân hàng."""
        problem = world.exam_only()
        lesson = make_lesson(session, world.course)
        session.commit()
        [copy] = problem_service.copy_problems_to_lesson(
            session, [problem.problem_id], lesson, world.teacher
        )
        assert copy.source_problem_id is None


class TestExamSolveCountsAsProgress:
    def test_solving_the_exam_copy_counts_for_the_roadmap_problem(self, session, world, queued):
        stage = make_stage(session, 1)
        make_stage_item(session, stage, world.bank, "practice")
        session.commit()
        copy = world.copy(world.bank)
        attempt = world.start_attempt()
        session.add(ExamDraft(
            attempt_id=attempt.attempt_id, problem_id=copy.problem_id, language="python",
            code=CODE + "# done", updated_at=now_utc(),
        ))
        session.commit()

        exam_service.finalize_attempt(session, attempt.attempt_id, "manual")
        submission = session.exec(select(Submission)).one()
        assert queued == [(submission.submission_id, False)]
        submission.status = "accepted"
        session.add(submission)
        session.commit()
        progress.sync_progress(session, world.student.user_id)

        solve = session.exec(select(ProblemSolve)).one()
        assert (solve.problem_id, solve.counts_for_streak) == (world.bank.problem_id, True)


class TestSourceProblemDuringAttempt:
    """Đang thi thì không dùng được bài gốc ở khu luyện tập để thử testcase ẩn."""

    @pytest.fixture
    def practiced(self, session, world) -> Submission:
        """Sinh viên đã từng nộp bài gốc, nên bình thường vẫn vào lại được."""
        submission = make_submission(session, world.bank, world.student, status="internal_error")
        session.commit()
        return submission

    def _responses(self, client, world, practiced):
        act_as(world.student)
        problem = f"/practice/problems/{world.bank.problem_id}"
        submission = f"/practice/submissions/{practiced.submission_id}"
        body = {"language": "python", "code": CODE}
        return [
            client.get(problem),
            client.post(f"{problem}/run", json=body),
            client.post(f"{problem}/submissions", json=body),
            client.get(submission),
            client.post(f"{submission}/regrade"),
            client.post(f"/ai/review/{practiced.submission_id}"),
            client.get(f"/ai/review/{practiced.submission_id}/usage"),
        ]

    def test_everything_is_locked(self, client, world, practiced, queued):
        world.copy(world.bank)
        world.start_attempt()

        for response in self._responses(client, world, practiced):
            assert response.status_code == 409
            assert response.json()["error_code"] == "PROBLEM_IN_EXAM"
        assert queued == []

    @pytest.mark.parametrize("case", ["not_started", "submitted", "other_problem", "other_student"])
    def test_open_otherwise(self, client, session, world, practiced, queued, case):
        if case == "other_problem":
            world.exam_only()
        else:
            world.copy(world.bank)
        if case != "not_started":
            attempt = world.start_attempt()
            if case == "submitted":
                attempt.status = "submitted"
            elif case == "other_student":
                attempt.student_id = make_user(session, "6751071002", Role.STUDENT).user_id
            session.add(attempt)
            session.commit()
        act_as(world.student)

        assert client.get(f"/practice/problems/{world.bank.problem_id}").status_code == 200
        assert client.get(f"/practice/submissions/{practiced.submission_id}").status_code == 200


class TestExamProblemOutsideBankApis:
    def test_pending_exam_submission_does_not_block_practice(self, client, session, world, queued):
        make_submission(session, world.bank, world.student, status="wrong_answer")
        make_submission(
            session, world.exam_only(), world.student, status="pending", submitted_datetime=now_utc()
        )
        session.commit()
        act_as(world.student)

        response = client.post(
            f"/practice/problems/{world.bank.problem_id}/submissions",
            json={"language": "python", "code": CODE},
        )
        assert response.status_code == 202, response.text

    def test_admin_cannot_change_it_through_the_bank(self, client, session, world):
        problem_id = world.exam_only().problem_id
        act_as(world.admin)
        testcase = {"input": [[1, 2], 3], "expected_output": [0, 1], "is_sample": True}

        assert client.patch(f"/problems/{problem_id}", json={"title": "Đổi"}).status_code == 404
        assert client.delete(f"/problems/{problem_id}").status_code == 404
        response = client.post(
            f"/problems/{problem_id}/testcases",
            json=testcase,
        )
        assert response.status_code == 404, response.text
        session.expire_all()
        assert session.get(Problem, problem_id).title == "Chỉ có trong đề"

    def test_copy_locks_only_bank_problems(self, session, world):
        copy, own = world.copy(world.bank), world.exam_only()
        locked = problem_service._lock_bank_sources(session, [copy.problem_id, own.problem_id])
        assert locked == [world.bank.problem_id]

    def test_copy_into_exam_locks_before_reading(self, world, monkeypatch):
        steps = []
        for name in ("_lock_bank_sources", "assert_can_copy_problems", "load_copy_sources"):
            real = getattr(problem_service, name)
            monkeypatch.setattr(
                problem_service, name,
                lambda *args, _name=name, _real=real, **kw: (steps.append(_name), _real(*args, **kw))[1],
            )
        world.copy(world.bank)
        assert steps == ["_lock_bank_sources", "assert_can_copy_problems", "load_copy_sources"]
