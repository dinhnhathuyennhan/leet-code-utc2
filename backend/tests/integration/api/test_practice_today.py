"""``GET /practice/today`` và quyền mở bài hôm nay qua HTTP.

Phân quyền theo vai trò: test_practice_access. Cách chọn bài: unit test của ``daily_service``.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import VN_TZ
from app.main import app
from app.modules.practice import daily_service, streak, submission_service
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from tests.support.fixtures.builders import (
    make_course,
    make_daily_problem,
    make_lesson,
    make_problem,
    make_testcase,
    make_user,
)

pytest_plugins = ("tests.support.fixtures.api_fixtures",)


def test_new_student_without_problems(client, session, monkeypatch):
    student = make_user(session, "6451000001", Role.STUDENT)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: student
    # 18:00 UTC ngày 09/01 đã là 01:00 ngày 10/01 giờ VN
    now = datetime(2026, 1, 9, 18, 0, tzinfo=UTC)
    monkeypatch.setattr(daily_service, "now_utc", lambda: now)

    response = client.get("/practice/today")

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["date"], body["problem"]) == ("2026-01-10", None)
    calendar = body["streak"].pop("calendar")
    assert body["streak"] == {
        "current": 0, "longest": 0, "freezes_left": 2, "freezes_per_month": 2,
        "lit_today": False, "waiting": None,
    }
    today = date(2026, 1, 10)
    assert calendar == [
        {"day": (today - timedelta(days=offset)).isoformat(), "status": "none"}
        for offset in range(29, -1, -1)
    ]


# ─── Giao bài và quyền mở bài hôm nay ─────────────────────────────────────────

TODAY = date(2026, 3, 15)
CODE = {"language": "python", "code": "def two_sum(nums, target):\n    return [0, 1]\n"}


@pytest.fixture
def student(session):
    user = make_user(session, "6451000001", Role.STUDENT)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return user


@pytest.fixture
def at(monkeypatch):
    """Đặt giờ hiện tại của cả trang bài hôm nay lẫn quyền mở bài; trả giờ UTC như hàm thật."""

    def set_now(now):
        for module in (daily_service, submission_service):
            monkeypatch.setattr(module, "now_utc", lambda: now.astimezone(UTC))

    # 00:30 giờ VN: theo UTC vẫn là ngày hôm trước
    set_now(datetime(2026, 3, 15, 0, 30, tzinfo=VN_TZ))
    return set_now


@pytest.fixture(autouse=True)
def judge(monkeypatch, engine):
    """Judge0 giả luôn đúng; bài nộp nằm yên ở hàng đợi."""
    result = Judge0Result(
        token="t", status_id=STATUS_ACCEPTED, stdout="", stderr=None, compile_output=None,
        message=None, time=0.01, memory=1000,
    )
    monkeypatch.setattr(judge_service, "engine", engine)
    monkeypatch.setattr(
        judge_service, "_judge_testcases", lambda *a, **k: [(result, "accepted", [0, 1])]
    )
    monkeypatch.setattr(grading_queue, "enqueue", lambda *a, **k: None)


def _bank_problem(session, title="Bank", **overrides):
    """Bài không thuộc chặng nào: chỉ mở được nhờ là bài hôm nay."""
    problem = make_problem(session, title=title, total_number_testcase=2, **overrides)
    make_testcase(session, problem, is_sample=True)
    make_testcase(
        session, problem, input_value="[[987,654,321],1641]", expected_output="[654,987]"
    )
    session.commit()
    return problem


def _call_all(client, problem_id):
    """Mã trạng thái khi mở, chạy thử rồi nộp."""
    url = f"/practice/problems/{problem_id}"
    return (
        client.get(url).status_code,
        client.post(f"{url}/run", json=CODE).status_code,
        client.post(f"{url}/submissions", json=CODE).status_code,
    )


def test_daily_problem_is_returned_and_opened(client, session, student, at):
    problem = _bank_problem(session, level="medium")
    problem_id = problem.problem_id
    assert client.get(f"/practice/problems/{problem_id}").status_code == 404

    response = client.get("/practice/today")

    assert response.status_code == 200, response.text
    assert response.json()["date"] == "2026-03-15"
    assert response.json()["problem"] == {
        "problem_id": problem_id, "title": "Bank", "level": "medium",
        "source": "bank", "done": False,
    }
    detail = client.get(f"/practice/problems/{problem_id}")
    assert (detail.status_code, detail.json()["stage_id"]) == (200, None)
    assert len(detail.json()["testcases"]) == 1
    for text in (response.text, detail.text):
        assert "987" not in text.replace(" ", "")
    assert _call_all(client, problem_id) == (200, 200, 202)


@pytest.mark.parametrize(
    ("offset", "expected"),
    [(0, (200, 200, 202)), (1, (200, 200, 202)), (2, (404, 404, 404))],
    ids=["today", "yesterday", "two days ago"],
)
def test_daily_problem_access_window(client, session, student, at, offset, expected):
    problem = _bank_problem(session)
    make_daily_problem(session, student, problem, TODAY - timedelta(days=offset))
    session.commit()

    assert _call_all(client, problem.problem_id) == expected


def test_open_before_midnight_and_submit_after(client, session, student, at):
    at(datetime(2026, 3, 14, 23, 59, tzinfo=VN_TZ))
    problem_id = _bank_problem(session).problem_id
    assert client.get("/practice/today").json()["problem"]["problem_id"] == problem_id

    at(datetime(2026, 3, 15, 0, 1, tzinfo=VN_TZ))

    assert client.post(
        f"/practice/problems/{problem_id}/submissions", json=CODE
    ).status_code == 202


def test_daily_problem_of_another_student_is_404(client, session, student, at):
    problem = _bank_problem(session)
    other = make_user(session, "6451000002", Role.STUDENT)
    make_daily_problem(session, other, problem, TODAY)
    session.commit()

    assert _call_all(client, problem.problem_id) == (404, 404, 404)


@pytest.mark.parametrize("offset", [0, 1])
def test_disabled_daily_problem_cannot_be_opened(client, session, student, at, offset):
    problem = _bank_problem(session, practice_enabled=False)
    make_daily_problem(session, student, problem, TODAY - timedelta(days=offset))
    session.commit()

    assert _call_all(client, problem.problem_id) == (404, 404, 404)


def test_class_problem_is_404_even_with_a_daily_row(client, session, student, at):
    """Bài của lớp không bao giờ vào được khu luyện tập, kể cả khi dữ liệu bị ghi sai."""
    teacher = make_user(session, "GV001", Role.TEACHER)
    lesson = make_lesson(session, make_course(session, teacher, "CS101"))
    problem = _bank_problem(session, lesson_id=lesson.lesson_id)
    make_daily_problem(session, student, problem, TODAY)
    session.commit()

    assert _call_all(client, problem.problem_id) == (404, 404, 404)


def test_streak_state_is_passed_through(client, session, student, at, monkeypatch):
    """Trạng thái chờ lấy trước khi bù tiến độ được đưa nguyên vào phần lửa."""
    waiting = streak.WaitingDays(days=frozenset({TODAY - timedelta(days=1)}), reason="grading")
    monkeypatch.setattr(streak, "waiting_days", lambda *args: waiting)
    _bank_problem(session)

    body = client.get("/practice/today").json()

    assert body["streak"]["waiting"] == "grading"
    assert body["problem"] is not None
