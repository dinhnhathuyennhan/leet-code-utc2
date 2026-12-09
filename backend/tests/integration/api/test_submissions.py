"""Integration: bài nộp qua HTTP.

- Luồng chính: sinh viên nộp → worker chấm (Judge0 giả chạy code Python thật) → xem kết quả.
- Chặn nộp: chưa ghi danh, bài chưa mở, quá hạn, không phải sinh viên.
- Run chỉ chạy testcase mẫu, không tạo bài nộp.
- Giảng viên ghi đè điểm / nhận xét; phân quyền xem bài nộp giữa các sinh viên.
- Chấm lại bài lỗi hệ thống (regrade).
"""

import itertools
import subprocess
import sys
from datetime import timedelta
from typing import ClassVar

import pytest
from sqlmodel import select

from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import now_utc
from app.main import app
from app.models.entities import Submission
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.signature.drivers import cases_stdin
from app.modules.submissions.judge0.judge0_client import Judge0Result
from tests.support.fixtures.builders import make_enrollment, make_testcase, make_user

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.submission_fixtures",
)


class TestRegradeSubmissionRoute:
    def test_regrade_internal_error_submission_returns_pending(
        self,
        client,
        session,
        submission_teacher,
        submission_student,
        pending_error_submission,
        monkeypatch,
    ):
        pending_error_submission.status = "internal_error"
        session.add(pending_error_submission)
        session.commit()
        app.dependency_overrides[get_current_user] = lambda: submission_teacher
        queued: list[int] = []
        monkeypatch.setattr(
            "app.modules.submissions.judge0.grading_queue.enqueue",
            lambda submission_id, *args: queued.append(submission_id),
        )

        response = client.post(
            f"/submissions/{pending_error_submission.submission_id}/regrade"
        )

        assert response.status_code == 202
        assert response.json() == {
            "submission_id": pending_error_submission.submission_id,
            "status": "pending",
        }
        assert queued == [pending_error_submission.submission_id]

    def test_regrade_rejects_student(self, client, submission_student, pending_error_submission):
        app.dependency_overrides[get_current_user] = lambda: submission_student

        response = client.post(
            f"/submissions/{pending_error_submission.submission_id}/regrade"
        )

        assert response.status_code == 403

    def test_regrade_other_teachers_submission_returns_404(
        self,
        client,
        session,
        pending_error_submission,
        monkeypatch,
    ):
        other_teacher = make_user(session, "GV002", Role.TEACHER)
        pending_error_submission.status = "internal_error"
        session.add(pending_error_submission)
        session.commit()
        app.dependency_overrides[get_current_user] = lambda: other_teacher
        queued: list[int] = []
        monkeypatch.setattr(
            "app.modules.submissions.judge0.grading_queue.enqueue",
            lambda submission_id, *args: queued.append(submission_id),
        )

        response = client.post(
            f"/submissions/{pending_error_submission.submission_id}/regrade"
        )

        assert response.status_code == 404
        assert queued == []
        session.refresh(pending_error_submission)
        assert pending_error_submission.status == "internal_error"


# ============================================================ luồng nộp bài
# Two Sum: 3 test mẫu + 1 test ẩn. (input, expected, is_sample)
CASES = [
    ("[[2,7,11,15],9]", "[0,1]", True),
    ("[[3,2,4],6]", "[1,2]", True),
    ("[[3,3],6]", "[0,1]", True),
    ("[[1,5,9],14]", "[1,2]", False),
]
CORRECT = (
    "def two_sum(nums, target):\n"
    "    seen = {}\n"
    "    for i, x in enumerate(nums):\n"
    "        if target - x in seen:\n"
    "            return [seen[target - x], i]\n"
    "        seen[x] = i\n"
)
ALWAYS_0_1 = "def two_sum(nums, target):\n    return [0, 1]\n"  # đúng test 1 và 3
SYNTAX_ERROR = "def two_sum(nums, target)\n    return []\n"


class LocalJudge0:
    """Judge0 giả: chạy source (đã bọc driver) bằng Python hiện tại, trả kết quả theo token.

    Giữ nguyên phần việc của backend (sinh driver, đọc dấu mốc, so output, tổng hợp
    trạng thái); chỉ thay phần gọi HTTP tới Judge0.
    """

    results: ClassVar[dict[str, Judge0Result]] = {}
    batches: ClassVar[list[list[str]]] = []
    _ids = itertools.count(1)

    def __init__(self, *args, **kwargs):
        pass

    def create_batch(self, source, language, stdins, time_limit_seconds, limits=None):
        assert language == "python"
        LocalJudge0.batches.append(list(stdins))
        tokens = []
        for stdin in stdins:
            proc = subprocess.run(
                [sys.executable, "-c", source], input=stdin, capture_output=True, text=True,
                timeout=30,
            )
            token = f"token-{next(LocalJudge0._ids)}"
            LocalJudge0.results[token] = Judge0Result(
                token=token, status_id=3 if proc.returncode == 0 else 11,
                stdout=proc.stdout, stderr=proc.stderr or None, compile_output=None,
                message=None, time=0.01, memory=1000,
            )
            tokens.append(token)
        return tokens

    def wait_for_results(self, tokens, timeout_seconds, heartbeat=None):
        return [LocalJudge0.results[token] for token in tokens]

    def close(self):
        pass


@pytest.fixture
def judge0(monkeypatch, engine):
    """Judge0 giả + hàng đợi ghi lại id thay vì chấm nền (test tự gọi grade_submission)."""
    LocalJudge0.results.clear()
    LocalJudge0.batches.clear()
    queued: list[int] = []
    monkeypatch.setattr(judge_service, "Judge0Client", LocalJudge0)
    monkeypatch.setattr(judge_service, "engine", engine)
    monkeypatch.setattr(
        "app.modules.submissions.judge0.grading_queue.enqueue",
        lambda submission_id, *args: queued.append(submission_id),
    )
    return queued


@pytest.fixture
def login_as():
    def _login(user):
        app.dependency_overrides[get_current_user] = lambda: user

    return _login


@pytest.fixture
def open_problem(session, submission_problem, submission_course, submission_student):
    """Bài đang mở (hôm qua → ngày mai), đủ testcase, sinh viên SV001 đã ghi danh."""
    submission_problem.start_datetime = now_utc() - timedelta(days=1)
    submission_problem.end_datetime = now_utc() + timedelta(days=1)
    for input_value, expected, is_sample in CASES:
        make_testcase(
            session, submission_problem, input_value=input_value, expected_output=expected,
            is_sample=is_sample,
        )
    submission_problem.total_number_testcase = len(CASES)
    make_enrollment(session, submission_course, submission_student)
    session.commit()
    return submission_problem


@pytest.fixture
def problem_url(submission_course, submission_lesson, open_problem):
    return (
        f"/courses/{submission_course.course_id}/lessons/{submission_lesson.lesson_id}"
        f"/problems/{open_problem.problem_id}"
    )


def _submit_and_grade(client, problem_url, code, judge0) -> int:
    response = client.post(f"{problem_url}/submissions", json={"language": "python", "code": code})
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    submission_id = response.json()["submission_id"]
    assert judge0[-1] == submission_id  # route đưa bài vào hàng đợi chấm

    judge_service.grade_submission(submission_id)  # việc worker nền làm
    return submission_id


class TestSubmitAndGradeFlow:
    def test_correct_solution_is_accepted_and_hidden_data_is_not_leaked(
        self, client, login_as, problem_url, submission_student, judge0
    ):
        login_as(submission_student)

        submission_id = _submit_and_grade(client, problem_url, CORRECT, judge0)

        result = client.get(f"/submissions/{submission_id}/result").json()
        assert result["status"] == "accepted"
        assert (result["passed_count"], result["total_testcases"]) == (4, 4)

        detail = client.get(f"/submissions/mine/{submission_id}").json()
        assert [case["status"] for case in detail["testcase_results"]] == ["accepted"] * 4
        assert [case["is_sample"] for case in detail["testcase_results"]] == [True] * 3 + [False]
        # Chỉ testcase mẫu mới kèm dữ liệu input/expected_output.
        assert len(detail["testcases"]) == 3
        assert all(case["is_sample"] for case in detail["testcases"])

    def test_partially_correct_solution_counts_passed_tests(
        self, client, login_as, problem_url, submission_student, judge0
    ):
        login_as(submission_student)

        submission_id = _submit_and_grade(client, problem_url, ALWAYS_0_1, judge0)

        result = client.get(f"/submissions/{submission_id}/result").json()
        assert result["status"] == "wrong_answer"
        assert result["passed_count"] == 2
        statuses = client.get(f"/submissions/mine/{submission_id}").json()["testcase_results"]
        assert [case["status"] for case in statuses] == [
            "accepted", "wrong_answer", "accepted", "wrong_answer",
        ]

    def test_syntax_error_is_reported_as_compile_error(
        self, client, login_as, problem_url, submission_student, judge0
    ):
        login_as(submission_student)

        submission_id = _submit_and_grade(client, problem_url, SYNTAX_ERROR, judge0)

        result = client.get(f"/submissions/{submission_id}/result").json()
        assert result["status"] == "compile_error"
        assert result["passed_count"] == 0
        assert "SyntaxError" in result["compile_output"]

    def test_second_submit_while_first_is_pending_is_rejected(
        self, client, login_as, problem_url, submission_student, judge0
    ):
        login_as(submission_student)
        body = {"language": "python", "code": CORRECT}

        assert client.post(f"{problem_url}/submissions", json=body).status_code == 202
        assert client.post(f"{problem_url}/submissions", json=body).status_code == 409


class TestSubmitGuards:
    def _submit(self, client, problem_url):
        return client.post(
            f"{problem_url}/submissions", json={"language": "python", "code": CORRECT}
        )

    def test_student_not_enrolled_is_forbidden(
        self, client, session, login_as, problem_url, judge0
    ):
        login_as(make_user(session, "SV999", Role.STUDENT))

        assert self._submit(client, problem_url).status_code == 403
        assert judge0 == []

    def test_problem_not_open_yet_is_not_found(
        self, client, session, login_as, problem_url, open_problem, submission_student, judge0
    ):
        open_problem.start_datetime = now_utc() + timedelta(hours=2)
        session.commit()
        login_as(submission_student)

        assert self._submit(client, problem_url).status_code == 404

    def test_submission_after_deadline_is_closed(
        self, client, session, login_as, problem_url, open_problem, submission_student, judge0
    ):
        open_problem.end_datetime = now_utc() - timedelta(minutes=1)
        session.commit()
        login_as(submission_student)

        response = self._submit(client, problem_url)

        assert response.status_code == 403
        assert response.json()["error_code"] == "SUBMISSION_CLOSED"
        assert session.exec(select(Submission)).all() == []

    def test_teacher_cannot_submit(self, client, login_as, problem_url, submission_teacher, judge0):
        login_as(submission_teacher)

        assert self._submit(client, problem_url).status_code == 403


class TestRunRoute:
    def test_run_uses_only_samples_and_creates_no_submission(
        self, client, session, login_as, problem_url, submission_student, judge0
    ):
        login_as(submission_student)

        response = client.post(f"{problem_url}/run", json={"language": "python", "code": CORRECT})

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"
        assert len(body["cases"]) == 3
        # Mọi testcase mẫu gửi chung một lần chạy (JUDGE_BATCH_TESTCASES)
        assert LocalJudge0.batches == [[cases_stdin([case[0] for case in CASES if case[2]])]]
        assert session.exec(select(Submission)).all() == []
        assert judge0 == []


# ============================================== ghi đè điểm và quyền xem bài nộp
@pytest.fixture
def graded_submission(client, login_as, problem_url, submission_student, judge0):
    login_as(submission_student)
    return _submit_and_grade(client, problem_url, ALWAYS_0_1, judge0)


class TestTeacherOverride:
    def test_course_teacher_sets_score_and_feedback(
        self, client, login_as, submission_teacher, graded_submission
    ):
        login_as(submission_teacher)

        response = client.patch(
            f"/submissions/{graded_submission}",
            json={"manual_score": 8.5, "feedback": "  Thiếu trường hợp phần tử trùng  "},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["manual_score"] == 8.5
        assert body["feedback"] == "Thiếu trường hợp phần tử trùng"
        assert body["status"] == "wrong_answer"  # trạng thái chấm máy giữ nguyên

        cleared = client.patch(f"/submissions/{graded_submission}", json={"manual_score": None})
        assert cleared.json()["manual_score"] is None
        assert cleared.json()["feedback"] == "Thiếu trường hợp phần tử trùng"

    @pytest.mark.parametrize(
        "body", [{"status": "accepted"}, {"manual_score": 11}, {"manual_score": -1}],
        ids=["status", "score-above-10", "negative-score"],
    )
    def test_invalid_override_is_rejected(
        self, client, login_as, submission_teacher, graded_submission, body
    ):
        login_as(submission_teacher)

        assert client.patch(f"/submissions/{graded_submission}", json=body).status_code == 422

    def test_student_and_other_teacher_cannot_override(
        self, client, session, login_as, submission_student, graded_submission
    ):
        login_as(submission_student)
        assert client.patch(
            f"/submissions/{graded_submission}", json={"manual_score": 10}
        ).status_code == 403

        login_as(make_user(session, "GV002", Role.TEACHER))
        assert client.patch(
            f"/submissions/{graded_submission}", json={"manual_score": 10}
        ).status_code == 404
        assert client.get(f"/submissions/{graded_submission}").status_code == 404


class TestSubmissionVisibility:
    def test_student_cannot_see_another_students_submission(
        self, client, session, login_as, submission_course, graded_submission
    ):
        mine = client.get("/submissions/mine").json()["items"]  # chủ bài vẫn thấy bài mình
        assert [item["id"] for item in mine] == [graded_submission]

        classmate = make_user(session, "SV002", Role.STUDENT)
        make_enrollment(session, submission_course, classmate)
        session.commit()
        login_as(classmate)

        assert client.get(f"/submissions/{graded_submission}/result").status_code == 404
        assert client.get(f"/submissions/mine/{graded_submission}").status_code == 404
        assert client.get(f"/submissions/{graded_submission}").status_code == 403
        assert client.get("/submissions/mine").json()["items"] == []
