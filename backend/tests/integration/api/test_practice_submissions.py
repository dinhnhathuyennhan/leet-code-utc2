"""Integration: làm bài và nộp bài ở khu luyện tập qua HTTP.

- Quyền vào bài: chặng đang mở, hoặc đã từng nộp; còn lại 404.
- Nộp, chấm lại: mỗi sinh viên một bài đang chấm, thứ tự khoá user → problem → submission.
- Lịch sử và chi tiết: chỉ của chính mình, không lộ testcase ẩn.
- Admin chấm lại hàng loạt; bài luyện tập không lọt sang phía lớp học.
"""

import json
from datetime import timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlmodel import Session, select

from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import as_utc, now_utc
from app.main import app
from app.models import ProblemSolve, RoadmapItem, StudentStage, Submission, Testcase
from app.modules.practice import progress, submission_service
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_submission,
    make_testcase,
    make_user,
)
from tests.support.query_counter import count_queries

pytest_plugins = ("tests.support.fixtures.api_fixtures",)

CODE = {"language": "python", "code": "def two_sum(nums, target):\n    return [0, 1]\n"}
HIDDEN_INPUT = "[[987,654,321],1641]"
HIDDEN_OUTPUT = "[654,987]"
OVER_TTL = judge_service.PENDING_TTL + timedelta(minutes=1)


def assert_no_hidden_data(text: str) -> None:
    """So cả cặp số: một số lẻ có thể trùng phần micro giây của giờ nộp."""
    compact = text.replace(" ", "")
    assert "987,654" not in compact
    assert "654,987" not in compact


def _login(user) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


@pytest.fixture
def student(session):
    user = make_user(session, "SV001", Role.STUDENT)
    session.commit()
    _login(user)
    return user


@pytest.fixture
def other_student(session):
    return make_user(session, "SV002", Role.STUDENT)


@pytest.fixture
def as_admin(session):
    """Đăng nhập Admin; gọi sau khi dữ liệu của sinh viên đã dựng xong."""
    admin = make_user(session, "AD001", Role.ADMIN)
    return lambda: _login(admin)


@pytest.fixture(autouse=True)
def queued(monkeypatch, engine) -> list[int]:
    """Ghi lại bài vào hàng đợi luyện tập thay vì chấm nền."""
    monkeypatch.setattr(judge_service, "engine", engine)
    ids: list[int] = []

    def enqueue(submission_id, delay_seconds=0, *, practice=False):
        assert practice, "bài luyện tập phải vào hàng đợi luyện tập"
        ids.append(submission_id)

    monkeypatch.setattr(grading_queue, "enqueue", enqueue)
    return ids


@pytest.fixture
def judge(monkeypatch):
    """Judge0 giả: đặt trạng thái từng testcase cho cả chạy thử lẫn chấm bài."""
    result = Judge0Result(
        token="t", status_id=STATUS_ACCEPTED, stdout="", stderr=None, compile_output=None,
        message=None, time=0.01, memory=1000,
    )

    def set_statuses(*statuses):
        judged = [(result, status, [0, 1]) for status in statuses]
        monkeypatch.setattr(judge_service, "_judge_testcases", lambda *a, **k: judged)
        monkeypatch.setattr(judge_service, "_grade_in_chunks", lambda *a, **k: judged)

    return set_statuses


def _bank_problem(session, title="Bank", **overrides):
    """Bài ngân hàng: 1 testcase mẫu, 1 testcase ẩn."""
    problem = make_problem(session, title=title, **{"total_number_testcase": 2, **overrides})
    make_testcase(session, problem, is_sample=True)
    make_testcase(session, problem, input_value=HIDDEN_INPUT, expected_output=HIDDEN_OUTPUT)
    return problem


@pytest.fixture
def stage(session):
    stage = make_stage(session, 1)
    session.commit()
    return stage


@pytest.fixture
def problem(session, stage):
    """Bài ở chặng 1; sinh viên chưa có dòng ``student_stage`` nào."""
    problem = _bank_problem(session)
    make_stage_item(session, stage, problem, "practice")
    session.commit()
    return problem


def _submit(client, problem_id):
    return client.post(f"/practice/problems/{problem_id}/submissions", json=CODE)


def _run(client, problem_id):
    return client.post(f"/practice/problems/{problem_id}/run", json=CODE)


def _regrade(client, submission):
    return client.post(f"/practice/submissions/{submission.submission_id}/regrade")


def _rejudge(client, problem):
    return client.post(f"/admin/practice/problems/{problem.problem_id}/rejudge")


def _active(session, problem, student, *, age=timedelta(0), requeued=False, status="pending"):
    """Bài đang chấm; ``requeued`` là bài cũ được đưa lại vào hàng đợi."""
    queued_at = now_utc() - age
    return make_submission(
        session, problem, student, status=status, queued_at=queued_at,
        submitted_datetime=queued_at - timedelta(days=1) if requeued else queued_at,
    )


def _delete_testcases(session, problem):
    for testcase in session.exec(
        select(Testcase).where(Testcase.problem_id == problem.problem_id)
    ).all():
        session.delete(testcase)


# ============================================================ quyền vào bài
class TestAccess:
    def test_stage_one_problem_opens_without_any_student_stage_row(
        self, client, session, student, stage, problem, queued, judge
    ):
        judge("accepted")
        assert session.exec(select(StudentStage)).all() == []

        response = client.get(f"/practice/problems/{problem.problem_id}")

        assert response.status_code == 200, response.text
        assert response.json()["stage_id"] == stage.stage_id
        assert _run(client, problem.problem_id).status_code == 200
        assert _submit(client, problem.problem_id).status_code == 202

    @pytest.mark.parametrize("action", ["run", "submit"])
    def test_first_request_may_be_run_or_submit(self, client, student, problem, judge, action):
        judge("accepted")
        problem_id = problem.problem_id

        response = (_run if action == "run" else _submit)(client, problem_id)

        assert response.status_code == (200 if action == "run" else 202), response.text

    def test_unavailable_problems_are_404_everywhere(
        self, client, session, student, stage, problem, queued
    ):
        locked, draft, outside = (_bank_problem(session, name) for name in ("L", "D", "O"))
        make_stage_item(session, make_stage(session, 2), locked, "practice")
        make_stage_item(session, make_stage(session, 3, status="draft"), draft, "practice")
        teacher = make_user(session, "GV001", Role.TEACHER)
        course = make_course(session, teacher, "CS101")
        make_enrollment(session, course, student)
        class_problem = _bank_problem(
            session, "C", lesson_id=make_lesson(session, course).lesson_id
        )
        # Kể cả khi đã nộp trên lớp, hay có dòng chặng chứa bài của lớp
        make_submission(session, class_problem, student)
        make_stage_item(session, stage, class_problem, "practice", 1)
        session.commit()
        ids = [p.problem_id for p in (locked, draft, outside, class_problem)] + [9999]

        for problem_id in ids:
            assert client.get(f"/practice/problems/{problem_id}").status_code == 404
            assert _run(client, problem_id).status_code == 404
            assert _submit(client, problem_id).status_code == 404
        assert queued == []

    def test_progress_is_synced_at_most_once_per_request(
        self, client, session, student, problem, monkeypatch, judge
    ):
        judge("accepted")
        calls = []
        sync = progress.sync_progress

        def spy(*args):
            calls.append(args)
            sync(*args)

        monkeypatch.setattr(progress, "sync_progress", spy)
        outside_id = _bank_problem(session, "O").problem_id
        session.commit()
        problem_id = problem.problem_id

        def syncs(request) -> int:
            calls.clear()
            request()
            return len(calls)

        assert syncs(lambda: _run(client, outside_id)) == 1
        assert syncs(lambda: _run(client, 9999)) == 0
        # Xem đề luôn bù tiến độ, chạy thử và nộp chỉ bù khi bài chưa mở
        assert syncs(lambda: client.get(f"/practice/problems/{outside_id}")) == 1
        assert syncs(lambda: client.get(f"/practice/problems/{problem_id}")) == 1
        assert syncs(lambda: _run(client, problem_id)) == 0
        assert syncs(lambda: _submit(client, problem_id)) == 0

    def test_submitted_problem_stays_open_after_leaving_the_roadmap(
        self, client, session, student, stage, problem, judge
    ):
        judge("accepted")
        make_submission(session, problem, student)
        stage.status = "draft"
        session.commit()
        problem_id = problem.problem_id

        response = client.get(f"/practice/problems/{problem_id}")
        assert response.status_code == 200
        assert response.json()["stage_id"] is None  # không dẫn tới chặng không mở được

        session.delete(session.exec(select(RoadmapItem)).one())
        session.commit()
        assert client.get(f"/practice/problems/{problem_id}").status_code == 200
        assert _run(client, problem_id).status_code == 200
        assert _submit(client, problem_id).status_code == 202

    def test_submission_of_another_student_does_not_open_the_problem(
        self, client, session, student, other_student
    ):
        outside = _bank_problem(session, "O")
        make_submission(session, outside, other_student)
        session.commit()

        assert client.get(f"/practice/problems/{outside.problem_id}").status_code == 404

    def test_disabled_problem_is_readable_but_cannot_run_or_submit(
        self, client, session, student, problem, queued
    ):
        submission = make_submission(session, problem, student)
        problem.practice_enabled = False
        session.commit()
        problem_id, submission_id = problem.problem_id, submission.submission_id

        assert client.get(f"/practice/problems/{problem_id}").status_code == 200
        assert client.get(f"/practice/submissions/{submission_id}").status_code == 200
        assert client.get("/practice/submissions").json()["total"] == 1
        assert _run(client, problem_id).status_code == 409
        assert _submit(client, problem_id).status_code == 409
        assert queued == []


# ============================================================ xem đề, chạy thử
class TestProblemContent:
    def test_only_samples_are_returned(self, client, student, problem, judge):
        judge("accepted")
        problem_id = problem.problem_id

        detail = client.get(f"/practice/problems/{problem_id}")
        run = _run(client, problem_id)

        assert [case["is_sample"] for case in detail.json()["testcases"]] == [True]
        assert detail.json()["total_number_testcase"] == 2
        assert "python" in detail.json()["starter_codes"]
        assert "python" in detail.json()["supported_languages"]
        assert len(run.json()["cases"]) == 1
        assert_no_hidden_data(detail.text + run.text)

    def test_run_creates_no_submission(self, client, session, student, problem, judge, queued):
        judge("wrong_answer")

        response = _run(client, problem.problem_id)

        assert response.json()["status"] == "wrong_answer"
        assert session.exec(select(Submission)).all() == []
        assert queued == []

    def test_complexity_is_hidden_until_solved(self, client, session, student, problem):
        url = f"/practice/problems/{problem.problem_id}"
        before = client.get(url).json()
        make_solve(session, student, problem)
        session.commit()
        after = client.get(url).json()

        assert (before["solved"], before["complexity"]) == (False, None)
        assert (after["solved"], after["complexity"]) == (True, "O(n)")

    def test_accepted_submission_without_recorded_solve_counts_as_solved(
        self, client, session, student, problem
    ):
        """Giao diện tải lại đề ngay khi thấy ``accepted``, có thể trước khi tiến độ kịp ghi."""
        url = f"/practice/problems/{problem.problem_id}"
        assert client.get(url).json()["solved"] is False  # chặng đã mở, bài đã vào được
        make_submission(session, problem, student, status="accepted")
        session.commit()
        assert session.exec(select(ProblemSolve)).all() == []

        body = client.get(url).json()

        assert (body["solved"], body["complexity"]) == (True, "O(n)")

    def test_solve_of_another_student_reveals_nothing(
        self, client, session, student, other_student, problem
    ):
        make_solve(session, other_student, problem)
        session.commit()

        body = client.get(f"/practice/problems/{problem.problem_id}").json()

        assert (body["solved"], body["complexity"]) == (False, None)


# ============================================================ nộp bài
class TestSubmit:
    def test_submit_then_grade_records_progress(
        self, client, session, student, problem, queued, judge
    ):
        judge("accepted", "accepted")
        problem_id = problem.problem_id

        response = _submit(client, problem_id)

        assert response.status_code == 202
        submission_id = response.json()["submission_id"]
        assert response.json()["status"] == "pending"
        assert queued == [submission_id]
        row = session.get(Submission, submission_id)
        assert row.queued_at == row.submitted_datetime

        judge_service.grade_submission(submission_id, practice=True)
        session.expire_all()
        body = client.get(f"/practice/problems/{problem_id}").json()
        assert (body["solved"], body["complexity"]) == (True, "O(n)")

    def test_unsupported_language_is_rejected(self, client, session, student, problem, monkeypatch, queued):
        monkeypatch.setattr(judge_service, "problem_languages", lambda problem: ["java"])

        response = _submit(client, problem.problem_id)

        assert response.status_code == 422
        assert response.json()["error_code"] == "UNSUPPORTED_LANGUAGE"
        assert queued == []

    @pytest.mark.parametrize("status", ["pending", "processing"])
    def test_active_submission_blocks_every_practice_problem(
        self, client, session, student, stage, problem, queued, status
    ):
        second = _bank_problem(session, "Second")
        make_stage_item(session, stage, second, "practice", 1)
        _active(session, problem, student, status=status)
        session.commit()
        ids = [problem.problem_id, second.problem_id]

        for problem_id in ids:
            assert _submit(client, problem_id).status_code == 409
        assert queued == []

    @pytest.mark.parametrize("setup", ["expired", "requeued", "class", "other_student"])
    def test_submissions_that_do_not_block(
        self, client, session, student, other_student, problem, setup
    ):
        if setup == "expired":
            _active(session, problem, student, age=OVER_TTL)
        elif setup == "requeued":  # đợt chấm lại của Admin
            _active(session, problem, student, requeued=True)
        elif setup == "class":
            course = make_course(session, make_user(session, "GV001", Role.TEACHER), "CS101")
            _active(session, make_problem(session, make_lesson(session, course)), student)
        else:
            _active(session, problem, other_student)
        session.commit()

        assert _submit(client, problem.problem_id).status_code == 202

    def test_problem_without_testcases_is_409_even_when_the_counter_is_stale(
        self, client, session, student, problem, queued
    ):
        _delete_testcases(session, problem)
        session.commit()
        assert problem.total_number_testcase == 2

        assert _submit(client, problem.problem_id).status_code == 409
        assert session.exec(select(Submission)).all() == []
        assert queued == []


# ============================================================ lịch sử, chi tiết
class TestHistory:
    def test_list_is_scoped_paged_and_newest_first(
        self, client, session, student, other_student, problem
    ):
        second = _bank_problem(session, "Second")
        now = now_utc()
        ids = [
            make_submission(
                session, target, student, submitted_datetime=now - timedelta(minutes=minutes),
                total_testcases=total,
            ).submission_id
            for target, minutes, total in ((problem, 3, 7), (second, 2, None), (problem, 1, None))
        ]
        make_submission(session, problem, other_student)
        course = make_course(session, make_user(session, "GV001", Role.TEACHER), "CS101")
        class_problem = make_problem(session, make_lesson(session, course))
        make_submission(session, class_problem, student)
        session.commit()
        problem_id, class_id = problem.problem_id, class_problem.problem_id

        first = client.get("/practice/submissions", params={"page_size": 2}).json()
        last = client.get("/practice/submissions", params={"page": 2, "page_size": 2}).json()
        beyond = client.get("/practice/submissions", params={"page": 9}).json()
        filtered = client.get("/practice/submissions", params={"problem_id": problem_id}).json()

        assert [item["id"] for item in first["items"]] == [ids[2], ids[1]]
        assert (first["total"], first["page"], first["page_size"]) == (3, 1, 2)
        assert [item["id"] for item in last["items"]] == [ids[0]]
        assert last["items"][0]["total_testcases"] == 7  # tổng lúc chấm
        assert first["items"][0]["total_testcases"] == 2  # chưa có thì lấy của đề
        assert (beyond["items"], beyond["total"], beyond["page_size"]) == ([], 3, 20)
        assert [item["id"] for item in filtered["items"]] == [ids[2], ids[0]]
        assert client.get(
            "/practice/submissions", params={"problem_id": class_id}
        ).status_code == 404

    @pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
    def test_invalid_paging_is_422(self, client, student, params):
        assert client.get("/practice/submissions", params=params).status_code == 422

    def _graded(self, session, problem, student, **overrides):
        cases = session.exec(
            select(Testcase).where(Testcase.problem_id == problem.problem_id)
            .order_by(Testcase.testcase_id)
        ).all()
        fields = {
            "passed_count": 1, "total_testcases": 2, "submitted_datetime": now_utc(),
            "testcase_results": [
                {"testcase_id": case.testcase_id, "status": status, "time": 0.01}
                for case, status in zip(cases, ("accepted", "wrong_answer"), strict=True)
            ],
        }
        submission = make_submission(session, problem, student, **{**fields, **overrides})
        session.commit()
        return submission

    def test_detail_shows_results_without_hidden_data(self, client, session, student, problem):
        submission = self._graded(session, problem, student)

        response = client.get(f"/practice/submissions/{submission.submission_id}")

        body = response.json()
        assert response.status_code == 200
        assert (body["passed_count"], body["total_testcases"]) == (1, 2)
        assert body["testcases_changed"] is False
        assert [case["status"] for case in body["testcases"]] == ["accepted"]
        assert body["testcase_results"] == [
            {"index": 1, "is_sample": True, "status": "accepted", "time": 0.01},
            {"index": 2, "is_sample": False, "status": "wrong_answer", "time": 0.01},
        ]
        assert_no_hidden_data(response.text)

    @pytest.mark.parametrize(("requeued", "changed"), [(False, True), (True, False)])
    def test_results_are_hidden_when_testcases_changed_after_queueing(
        self, client, session, student, problem, requeued, changed
    ):
        now = now_utc()
        submission = self._graded(
            session, problem, student, submitted_datetime=now - timedelta(hours=2),
            queued_at=now if requeued else now - timedelta(hours=2),
        )
        problem.testcases_updated_at = now - timedelta(hours=1)
        session.commit()

        body = client.get(f"/practice/submissions/{submission.submission_id}").json()

        assert body["testcases_changed"] is changed
        assert len(body["testcase_results"]) == (0 if changed else 2)
        assert [(case["status"], case["time"]) for case in body["testcases"]] == [
            (None, None) if changed else ("accepted", 0.01)
        ]
        assert (body["passed_count"], body["total_testcases"]) == (1, 2)

    def test_old_submission_without_queued_at_uses_submitted_time(
        self, client, session, student, problem
    ):
        submission = self._graded(session, problem, student, queued_at=None)
        problem.testcases_updated_at = now_utc() + timedelta(seconds=1)
        session.commit()

        body = client.get(f"/practice/submissions/{submission.submission_id}").json()

        assert body["testcases_changed"] is True

    def test_foreign_and_class_submissions_are_404(
        self, client, session, student, other_student, problem, queued
    ):
        course = make_course(session, make_user(session, "GV001", Role.TEACHER), "CS101")
        class_problem = make_problem(session, make_lesson(session, course))
        foreign = make_submission(session, problem, other_student, status="internal_error")
        in_class = make_submission(session, class_problem, student, status="internal_error")
        session.commit()
        ids = [foreign.submission_id, in_class.submission_id, 9999]

        for submission_id in ids:
            url = f"/practice/submissions/{submission_id}"
            assert client.get(url).status_code == 404
            assert client.post(f"{url}/regrade").status_code == 404
        assert queued == []


# ============================================================ sinh viên chấm lại
class TestRegrade:
    def test_internal_error_is_requeued_and_keeps_submit_time(
        self, client, session, student, problem, queued
    ):
        submission = make_submission(session, problem, student, status="internal_error")
        session.commit()
        submitted_at = submission.submitted_datetime
        submission_id = submission.submission_id

        response = _regrade(client, submission)

        assert response.status_code == 202
        assert response.json() == {"submission_id": submission_id, "status": "pending"}
        assert queued == [submission_id]
        session.refresh(submission)
        assert submission.submitted_datetime == submitted_at
        assert as_utc(submission.queued_at) > as_utc(submitted_at)

    @pytest.mark.parametrize("status", ["wrong_answer", "accepted", "pending", "processing"])
    def test_other_statuses_are_409(self, client, session, student, problem, queued, status):
        submission = make_submission(session, problem, student, status=status)
        session.commit()

        assert _regrade(client, submission).status_code == 409
        session.refresh(submission)
        assert submission.status == status
        assert queued == []

    @pytest.mark.parametrize("requeued", [False, True])
    def test_any_active_practice_submission_blocks(
        self, client, session, student, problem, queued, requeued
    ):
        submission = make_submission(session, problem, student, status="internal_error")
        _active(session, _bank_problem(session, "Other"), student, requeued=requeued)
        session.commit()

        assert _regrade(client, submission).status_code == 409
        assert queued == []

    def test_expired_active_submission_does_not_block(self, client, session, student, problem):
        submission = make_submission(session, problem, student, status="internal_error")
        _active(session, problem, student, age=OVER_TTL, requeued=True)
        session.commit()

        assert _regrade(client, submission).status_code == 202

    def test_problem_without_testcases_is_409(self, client, session, student, problem, queued):
        submission = make_submission(session, problem, student, status="internal_error")
        _delete_testcases(session, problem)
        session.commit()

        assert _regrade(client, submission).status_code == 409
        session.refresh(submission)
        assert submission.status == "internal_error"
        assert queued == []


# ============================================================ Admin chấm lại
class TestRejudgeFailed:
    def test_requeues_failed_submissions_of_unsolved_students(
        self, client, session, student, other_student, problem, queued, as_admin
    ):
        solved = make_user(session, "SV003", Role.STUDENT)
        unrecorded = make_user(session, "SV004", Role.STUDENT)
        in_class = make_user(session, "SV005", Role.STUDENT)
        failed = [
            make_submission(session, problem, student, status=status, passed_count=1)
            for status in ("wrong_answer", "internal_error", "compile_error")
        ]
        failed.append(
            make_submission(session, problem, other_student, status="time_limit_exceeded")
        )
        skipped = [
            _active(session, problem, student),
            _active(session, problem, other_student, status="processing"),
            make_submission(session, problem, solved),
            # Đã đạt nhưng chưa kịp ghi problem_solve
            make_submission(session, problem, unrecorded, status="accepted"),
            make_submission(session, problem, unrecorded),
            make_submission(session, problem, in_class),
            make_submission(session, _bank_problem(session, "Other"), student),
        ]
        make_solve(session, solved, problem)
        course = make_course(session, make_user(session, "GV001", Role.TEACHER), "CS101")
        copy = make_problem(
            session, make_lesson(session, course), source_problem_id=problem.problem_id
        )
        make_submission(session, copy, in_class, status="accepted")
        session.commit()
        submitted = {row.submission_id: row.submitted_datetime for row in failed}
        untouched = {row.submission_id: row.status for row in skipped}
        as_admin()

        response = _rejudge(client, problem)

        assert response.status_code == 200
        assert response.json() == {"queued": 4}
        assert queued == list(submitted)
        session.expire_all()
        for submission_id, submitted_at in submitted.items():
            row = session.get(Submission, submission_id)
            assert (row.status, row.passed_count) == ("pending", 0)
            assert row.submitted_datetime == submitted_at
            assert as_utc(row.queued_at) > as_utc(submitted_at)
        for submission_id, status in untouched.items():
            assert session.get(Submission, submission_id).status == status

        assert _rejudge(client, problem).json() == {"queued": 0}

    def test_class_problem_and_unknown_problem_are_404(self, client, session, student, queued, as_admin):
        course = make_course(session, make_user(session, "GV001", Role.TEACHER), "CS101")
        class_problem = _bank_problem(
            session, "C", lesson_id=make_lesson(session, course).lesson_id
        )
        submission = make_submission(session, class_problem, student)
        session.commit()
        as_admin()

        assert _rejudge(client, class_problem).status_code == 404
        assert client.post("/admin/practice/problems/9999/rejudge").status_code == 404
        session.refresh(submission)
        assert submission.status == "wrong_answer"
        assert queued == []

    def test_problem_without_testcases_is_409(self, client, session, student, problem, queued, as_admin):
        submission = make_submission(session, problem, student)
        _delete_testcases(session, problem)
        session.commit()
        as_admin()

        assert _rejudge(client, problem).status_code == 409
        session.refresh(submission)
        assert submission.status == "wrong_answer"
        assert queued == []

    def test_query_count_does_not_grow_with_submissions(
        self, session, engine, student, problem, queued
    ):
        def measure(count: int) -> int:
            for _ in range(count):
                make_submission(session, problem, student)
            session.commit()
            queued.clear()
            # Session mới như request thật: đối tượng có sẵn trong session sẽ che mất câu nạp thêm
            with Session(engine) as fresh, count_queries(engine) as queries:
                result = submission_service.rejudge_failed(fresh, problem_id)
            assert result.queued == len(queued) == count
            return queries.count

        problem_id = problem.problem_id
        assert measure(8) == measure(2)

    def test_running_rejudge_does_not_block_new_submissions(
        self, client, session, student, problem, as_admin
    ):
        make_submission(session, problem, student)
        session.commit()
        as_admin()
        assert _rejudge(client, problem).json() == {"queued": 1}
        _login(student)

        assert _submit(client, problem.problem_id).status_code == 202

    def test_interrupted_after_commit_is_recovered_by_start(
        self, client, session, engine, student, problem, monkeypatch, as_admin
    ):
        ids = [make_submission(session, problem, student).submission_id for _ in range(3)]
        session.commit()
        as_admin()
        calls: list[int] = []

        def stopping(submission_id, *args, **kwargs):
            if calls:
                raise RuntimeError("cannot schedule new futures after shutdown")
            calls.append(submission_id)

        with monkeypatch.context() as patch:
            patch.setattr(grading_queue, "enqueue", stopping)
            with pytest.raises(RuntimeError):
                _rejudge(client, problem)
        assert calls == ids[:1]
        session.rollback()  # chỉ những gì đã commit mới còn

        recovered: list[tuple[int, bool]] = []
        monkeypatch.setattr(grading_queue, "engine", engine)
        monkeypatch.setattr(grading_queue, "_get_executor", lambda: None)
        monkeypatch.setattr(grading_queue, "_get_practice_executor", lambda: None)
        monkeypatch.setattr(
            grading_queue, "enqueue",
            lambda submission_id, practice=False: recovered.append((submission_id, practice)),
        )
        grading_queue.start()

        assert sorted(recovered) == [(submission_id, True) for submission_id in ids]


# ============================================================ thứ tự khoá
class TestLocking:
    """SQLite bỏ qua khoá dòng, nên đọc câu lệnh biên dịch cho PostgreSQL."""

    @pytest.fixture
    def steps(self, session):
        """Thứ tự khoá, commit và ghi bài nộp của một request."""
        log: list[str] = []

        def on_execute(state):
            if not state.is_select:
                return
            sql = str(state.statement.compile(dialect=postgresql.dialect()))
            if " FOR " in sql:
                table = sql.split("FROM ", 1)[1].split()[0].strip('"')
                log.append(f"{table}: FOR {sql.rsplit(' FOR ', 1)[1]}")

        def on_flush(session, _context):
            if any(isinstance(row, Submission) for row in [*session.new, *session.dirty]):
                log.append("write submission")

        def on_commit(session):
            log.append("commit")

        event.listen(session, "do_orm_execute", on_execute)
        event.listen(session, "after_flush", on_flush)
        event.listen(session, "after_commit", on_commit)
        yield log
        event.remove(session, "do_orm_execute", on_execute)
        event.remove(session, "after_flush", on_flush)
        event.remove(session, "after_commit", on_commit)

    def test_submit_locks_user_then_problem_after_sync(
        self, client, student, problem, steps
    ):
        problem_id = problem.problem_id
        steps.clear()

        assert _submit(client, problem_id).status_code == 202

        # Phần đầu tới commit thứ nhất là sync_progress
        assert steps[steps.index("commit") + 1:] == [
            "user: FOR NO KEY UPDATE", "problem: FOR SHARE", "write submission", "commit",
        ]

    def test_regrade_locks_user_problem_then_submission(
        self, client, session, student, problem, steps
    ):
        submission = make_submission(session, problem, student, status="internal_error")
        session.commit()
        submission_id = submission.submission_id
        steps.clear()

        assert client.post(f"/practice/submissions/{submission_id}/regrade").status_code == 202

        assert steps == [
            "user: FOR NO KEY UPDATE", "problem: FOR SHARE",
            "submission: FOR UPDATE OF submission", "write submission", "commit",
        ]

    def test_rejudge_locks_problem_then_submissions(
        self, client, session, student, problem, steps, as_admin
    ):
        make_submission(session, problem, student)
        session.commit()
        problem_id = problem.problem_id
        as_admin()
        steps.clear()

        assert client.post(f"/admin/practice/problems/{problem_id}/rejudge").status_code == 200

        assert steps == [
            "problem: FOR SHARE", "submission: FOR UPDATE", "write submission", "commit",
        ]


# ============================================================ không ảnh hưởng lớp học
def test_practice_submissions_never_reach_class_views(client, session: Session, student, problem):
    teacher = make_user(session, "GV001", Role.TEACHER)
    course = make_course(session, teacher, "CS101")
    make_enrollment(session, course, student)
    # Bản sao trên lớp của chính bài đang luyện, sinh viên làm chưa đạt
    copy = _bank_problem(
        session, "Bank", lesson_id=make_lesson(session, course).lesson_id,
        source_problem_id=problem.problem_id,
    )
    make_submission(session, copy, student, passed_count=1)
    session.commit()
    student_id = student.user_id

    def class_views() -> str:
        _login(student)
        views = [
            client.get("/submissions/mine"),
            client.get(f"/students/{student_id}/dashboard"),
            client.get("/courses/CS101"),
        ]
        _login(teacher)
        views += [
            client.get("/submissions/pending", params={"include_graded": True}),
            client.get(f"/students/{student_id}/dashboard"),
            client.get("/courses/CS101"),
        ]
        assert [view.status_code for view in views] == [200] * len(views)
        export = client.get("/courses/CS101/grades/export")
        assert export.status_code == 200
        cells = [
            [list(row) for row in sheet.iter_rows(values_only=True)]
            for sheet in load_workbook(BytesIO(export.content)).worksheets
        ]
        return json.dumps([[view.json() for view in views], cells], default=str)

    before = class_views()
    for status in ("accepted", "wrong_answer", "pending"):
        make_submission(session, problem, student, status=status, passed_count=2)
    make_solve(session, student, problem)
    session.commit()

    assert class_views() == before
    _login(student)
    assert client.get("/practice/submissions").json()["total"] == 3
