"""Hình dạng ``GET /practice/today`` với sinh viên mới tinh (phân quyền: test_practice_access)."""

from datetime import date, datetime, timedelta

from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import VN_TZ
from app.main import app
from app.modules.practice import daily_service
from tests.support.fixtures.builders import make_user

pytest_plugins = ("tests.support.fixtures.api_fixtures",)


def test_new_student_without_problems(client, session, monkeypatch):
    student = make_user(session, "6451000001", Role.STUDENT)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: student
    # 18:00 UTC ngày 09/01 đã là 01:00 ngày 10/01 giờ VN
    now = datetime(2026, 1, 10, 1, 0, tzinfo=VN_TZ)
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
