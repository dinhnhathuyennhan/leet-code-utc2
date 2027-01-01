"""Luồng lửa và bài hôm nay qua nhiều ngày, qua API thật từ lúc nộp tới lúc chấm xong.

Dùng lại ``Flow`` của ``test_practice_flow.py`` (đăng nhập thật, Judge0 giả, hàng đợi chạy tay) và
đặt giờ hiện tại để đi qua từng ngày. Từng luật tính đã có unit test ở ``test_streak.py``,
``test_streak_days.py`` và ``test_daily_service.py``.
"""

import sys
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from app.core.utils.datetime_utils import VN_TZ
from tests.integration.api.test_practice_flow import CORRECT, COURSE, MOSTLY_WRONG, Flow

pytest_plugins = ("tests.integration.api.test_practice_flow",)  # fixture ``flow``

SetClock = Callable[..., None]


@pytest.fixture(autouse=True)
def clock(flow: Flow, monkeypatch) -> SetClock:
    """Đặt giờ hiện tại (tháng 3/2026, giờ VN) cho toàn bộ ứng dụng; token vẫn theo giờ thật."""

    def set_now(day: int, hour: int = 9, minute: int = 0) -> None:
        now = datetime(2026, 3, day, hour, minute, tzinfo=VN_TZ)
        replacements = {"now_utc": lambda: now.astimezone(UTC), "today_vn": lambda: now.date()}
        for module_name, module in list(sys.modules.items()):
            if module_name.startswith(("app.", "tests.integration.api.test_practice_flow")):
                for name, replacement in replacements.items():
                    if hasattr(module, name):
                        monkeypatch.setattr(module, name, replacement)

    set_now(10)
    return set_now


def _today(flow: Flow) -> dict:
    return flow.student("GET", "/practice/today").json()


def _streak(body: dict) -> tuple[int, int, int, bool]:
    """(chuỗi, kỷ lục, lượt còn lại, hôm nay đã có lửa)."""
    streak = body["streak"]
    return streak["current"], streak["longest"], streak["freezes_left"], streak["lit_today"]


def _calendar(body: dict, first: int, last: int) -> list[str]:
    """Trạng thái các ngày ``first``..``last`` của tháng 3 trên lịch."""
    status = {day["day"]: day["status"] for day in body["streak"]["calendar"]}
    return [status[f"2026-03-{day:02d}"] for day in range(first, last + 1)]


def _solve_daily(flow: Flow) -> dict:
    """Làm đúng bài hôm nay rồi mở lại trang, bài phải được đánh dấu đã xong."""
    problem = _today(flow)["problem"]
    assert problem["done"] is False
    assert flow.practise(problem["problem_id"]) == "accepted"
    body = _today(flow)
    assert body["problem"] == {**problem, "done": True}
    return body


def test_streak_grows_freezes_then_resets(flow: Flow, clock: SetClock):
    problem_ids = [flow.create_problem(f"Bài {index}") for index in range(4)]

    # Ngày 10: làm sai thì chưa có lửa, làm đúng mới có
    body = _today(flow)
    assert (body["date"], _streak(body)) == ("2026-03-10", (0, 0, 2, False))
    assert body["problem"]["problem_id"] == problem_ids[0]
    assert flow.practise(problem_ids[0], MOSTLY_WRONG) == "wrong_answer"
    assert _streak(_today(flow)) == (0, 0, 2, False)
    assert _streak(_solve_daily(flow)) == (1, 1, 2, True)

    # Ngày 11: bài mới, lửa hôm qua vẫn giữ khi chưa làm
    clock(11)
    body = _today(flow)
    assert body["problem"]["problem_id"] == problem_ids[1]
    assert _streak(body) == (1, 1, 2, False)
    assert _streak(_solve_daily(flow)) == (2, 2, 2, True)

    # Lỡ ngày 12: trừ một lượt, chuỗi còn nguyên
    clock(13)
    body = _today(flow)
    assert _streak(body) == (2, 2, 1, False)
    assert _calendar(body, 10, 13) == ["lit", "lit", "frozen", "none"]
    assert _streak(_solve_daily(flow)) == (3, 3, 1, True)

    # Lỡ ngày 14, 15, 16: lượt còn lại chỉ đỡ được ngày 14, chuỗi về 0 và kỷ lục còn
    clock(17)
    body = _today(flow)
    assert _streak(body) == (0, 3, 0, False)
    assert _calendar(body, 13, 17) == ["lit", "frozen", "none", "none", "none"]

    body = _solve_daily(flow)
    assert _streak(body) == (1, 3, 0, True)
    assert _calendar(body, 10, 17) == [
        "lit", "lit", "frozen", "lit", "frozen", "none", "none", "lit",
    ]


def test_submission_before_midnight_lights_the_day_it_was_submitted(flow: Flow, clock: SetClock):
    """Nộp 23:59, mở trang 00:01 rồi mới chấm xong."""
    _first, second, third = (flow.create_problem(f"Bài {index}") for index in range(3))
    assert _streak(_solve_daily(flow)) == (1, 1, 2, True)
    clock(11, 23, 59)
    assert _today(flow)["problem"]["problem_id"] == second
    flow.student(
        "POST", f"/practice/problems/{second}/submissions", expect=202,
        json={"language": "python", "code": CORRECT},
    )

    clock(12, 0, 1)
    body = _today(flow)
    # Chưa mất lửa, không trừ lượt, và hôm nay có bài khác để giữ lửa
    assert (_streak(body), body["streak"]["waiting"]) == ((1, 1, 2, False), "grading")
    assert _calendar(body, 10, 12) == ["lit", "pending", "none"]
    assert (body["problem"]["problem_id"], body["problem"]["done"]) == (third, False)

    clock(12, 0, 5)
    assert flow.practice_queue.run_all() == 1
    body = _today(flow)
    assert (_streak(body), body["streak"]["waiting"]) == ((2, 2, 2, False), None)
    assert _calendar(body, 10, 12) == ["lit", "lit", "none"]
    assert (body["problem"]["problem_id"], body["problem"]["done"]) == (third, False)


def test_class_solution_lights_the_day_without_changing_class_views(flow: Flow, clock: SetClock):
    source_id, other_id = flow.create_problem("Bài trên lớp"), flow.create_problem("Bài khác")
    class_problem = flow.open_class(source_id)
    [enrolled] = flow.teacher("GET", f"/courses/{COURSE}").json()["grades"]

    def class_views() -> dict:
        return {
            **flow.class_views(),
            "dashboard": flow.student("GET", f"/students/{enrolled['student_id']}/dashboard").json(),
        }

    # Bài đang mở ở lớp không được giao làm bài hôm nay
    body = _today(flow)
    assert (body["problem"]["problem_id"], _streak(body)) == (other_id, (0, 0, 2, False))

    assert flow.submit(class_problem, CORRECT)["status"] == "accepted"
    assert flow.class_score() == 10.0
    class_before = class_views()

    body = _today(flow)
    assert _streak(body) == (1, 1, 2, True)
    assert body["problem"]["done"] is False
    # Làm thêm bài hôm nay, rồi sang ngày mới: lớp không thấy gì thay đổi
    assert _streak(_solve_daily(flow)) == (1, 1, 2, True)
    assert class_views() == class_before
    clock(11)
    assert _streak(_today(flow)) == (1, 1, 2, False)
    assert class_views() == class_before


@pytest.mark.parametrize("open_page_first", [True, False])
def test_reviewing_an_old_problem_lights_the_day(
    flow: Flow, clock: SetClock, open_page_first: bool
):
    """Hết bài mới thì ôn bài cũ; làm lại trước khi mở trang cũng phải có lửa ngay lần gọi đầu."""
    problem_id = flow.create_problem("Bài duy nhất")
    _solve_daily(flow)
    clock(11)
    expected = {"problem_id": problem_id, "title": "Bài duy nhất", "level": "easy",
                "source": "review"}
    if open_page_first:
        body = _today(flow)
        assert body["problem"] == {**expected, "done": False}
        assert _streak(body) == (1, 1, 2, False)

    assert flow.practise(problem_id) == "accepted"

    body = _today(flow)
    assert body["problem"] == {**expected, "done": True}
    assert _streak(body) == (2, 2, 2, True)
    assert _calendar(body, 10, 11) == ["lit", "lit"]
