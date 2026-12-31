"""Luồng khu luyện tập từ đầu tới cuối qua API thật: đăng nhập, soạn đề, lộ trình, nộp, chấm.

Chỉ giả lập Judge0 (``FakeJudge0``); hai hàng đợi chấm chạy khi test yêu cầu thay vì ở luồng nền,
nên không phải chờ. Mỗi request dùng một session riêng như khi chạy thật. Từng endpoint đã
có test riêng ở ``test_admin_roadmap.py``, ``test_practice_roadmap.py`` và
``test_practice_submissions.py``.
"""

import json
import re
from collections.abc import Iterator
from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import Engine
from sqlmodel import Session

from app.core.database import get_session
from app.core.dependencies import Role
from app.core.security.passwords import hash_password
from app.core.utils.datetime_utils import today_vn
from app.main import app
from app.models import User
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result

PASSWORD = "Practice-Flow-123!"
CORRECT = "class Solution:\n    def solve(self, a, b):\n        return a + b\n"
# Chỉ đúng testcase đầu tiên (0 + 1), tức 1/10 testcase
MOSTLY_WRONG = "class Solution:\n    def solve(self, a, b):\n        return 1\n"
FULL_SECTIONS = ["practice"] * 3 + ["apply"] * 3
COURSE = "FLOW101"


class FakeJudge0:
    """Thay ``Judge0Client``: trả stdout đúng định dạng driver in ra, không chạy code."""

    def create_batch(self, source_code, language, stdins, time_limit_seconds, limits=None):
        marker = "\n" + re.search(r"@@CHAM_CODE_RESULT_V2_[0-9a-f]+@@", source_code).group()
        correct = "return a + b" in source_code
        self._results = []
        for token, stdin in enumerate(stdins):
            answers = [a + b if correct else 1 for a, b in json.loads(stdin)]
            stdout = "".join(f"{marker}{i}:0.001:{answer}" for i, answer in enumerate(answers))
            self._results.append(Judge0Result(
                token=str(token), status_id=STATUS_ACCEPTED, stdout=stdout, stderr=None,
                compile_output=None, message=None, time=0.01, memory=1000,
            ))
        return [result.token for result in self._results]

    def wait_for_results(self, tokens, timeout_seconds, heartbeat=None):
        return self._results

    def close(self):
        pass


class ManualQueue:
    """Thay executor của một hàng đợi: giữ việc lại tới khi test cho chạy."""

    def __init__(self):
        self.jobs = []

    def submit(self, function, *args):
        self.jobs.append((function, args))

    def run_all(self) -> int:
        jobs, self.jobs = self.jobs, []
        for function, args in jobs:
            function(*args)
        return len(jobs)


class Flow:
    """Các thao tác của ba người dùng, mỗi người đăng nhập bằng token thật."""

    def __init__(self, client: TestClient, class_queue: ManualQueue, practice_queue: ManualQueue):
        self._client = client
        self._tokens: dict[str, str] = {}
        self.class_queue = class_queue
        self.practice_queue = practice_queue

    def request(self, email: str, method: str, path: str, *, expect: int = 200, **kwargs):
        if email not in self._tokens:
            login = self._client.post("/auth/login", json={"email": email, "password": PASSWORD})
            assert login.status_code == 200, login.text
            self._tokens[email] = login.json()["access_token"]
        response = self._client.request(
            method, path, headers={"Authorization": f"Bearer {self._tokens[email]}"}, **kwargs
        )
        assert response.status_code == expect, f"{method} {path}: {response.text}"
        return response

    def admin(self, method: str, path: str, **kwargs):
        return self.request("admin@example.com", method, path, **kwargs)

    def teacher(self, method: str, path: str, **kwargs):
        return self.request("teacher@example.com", method, path, **kwargs)

    def student(self, method: str, path: str, **kwargs):
        return self.request("student@example.com", method, path, **kwargs)

    # ─── Admin ────────────────────────────────────────────────────────────

    def create_problem(self, title: str) -> int:
        """Bài ngân hàng ``solve(a, b) = a + b``: 10 testcase, 3 mẫu."""
        return self.admin("POST", "/problems", expect=201, json={
            "title": title, "description": "Tính tổng.", "constraints": "0 <= a, b",
            "level": "easy", "complexity": "O(1)", "time_limit_seconds": 2,
            "signature": {
                "function_name": "solve", "return_type": "int",
                "params": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
            },
            "start_datetime": "2026-01-01T00:00:00+07:00",
            "end_datetime": "2099-01-01T00:00:00+07:00",
            "testcases": [
                {"input": [i, i + 1], "expected_output": 2 * i + 1, "is_sample": i < 3}
                for i in range(10)
            ],
        }).json()["id"]

    def publish_stage(self, name: str) -> tuple[int, list[int]]:
        """Tạo chặng 3 luyện tay + 3 vận dụng rồi công bố; trả về id chặng và id các bài."""
        stage_id = self.admin("POST", "/admin/roadmap/stages", expect=201, json={
            "title_vi": name, "title_en": name, "reading_vi": "Bài đọc", "reading_en": "Reading",
        }).json()["stage_id"]
        url = f"/admin/roadmap/stages/{stage_id}"
        self.admin("POST", f"{url}/publish", expect=409)  # chưa có bài nào

        problem_ids = [self.create_problem(f"{name} {i}") for i in range(len(FULL_SECTIONS))]
        stage = self.admin("PUT", f"{url}/items", json={"items": [
            {"problem_id": problem_id, "section": section}
            for problem_id, section in zip(problem_ids, FULL_SECTIONS, strict=True)
        ]}).json()
        assert stage["publish_issues"] == []
        assert self.admin("POST", f"{url}/publish").json()["status"] == "published"
        return stage_id, problem_ids

    # ─── Giảng viên ───────────────────────────────────────────────────────

    def open_class(self, bank_problem_id: int) -> str:
        """Lớp có một buổi đang mở, chép bài từ ngân hàng; trả về đường dẫn của bản sao."""
        today = today_vn()
        self.teacher("POST", "/courses", expect=201, json={
            "course_id": COURSE, "course_name": "Lập trình", "term": "HK1",
            "start_date": "2026-01-01T00:00:00+07:00", "end_date": "2099-01-01T00:00:00+07:00",
        })
        self.teacher("POST", f"/courses/{COURSE}/enrollments", expect=201,
                     json={"student_code": "6451071001"})
        course = self.teacher("POST", f"/courses/{COURSE}/lessons", expect=201, json={
            "lesson_name": "Buổi 1", "start_date": str(today - timedelta(days=1)),
            "end_date": str(today + timedelta(days=1)), "problem_ids": [bank_problem_id],
        }).json()
        [lesson] = course["sessions"]
        [copy] = lesson["problems"]
        assert copy["id"] != bank_problem_id
        return f"/courses/{COURSE}/lessons/{lesson['id']}/problems/{copy['id']}"

    def class_views(self) -> dict:
        """Mọi nơi giảng viên và sinh viên thấy kết quả của lớp, gồm cả file Excel."""
        export = self.teacher("GET", f"/courses/{COURSE}/grades/export")
        return {
            "course": self.teacher("GET", f"/courses/{COURSE}").json(),
            "submissions": self.teacher(
                "GET", "/submissions/pending", params={"include_graded": True}
            ).json(),
            "mine": self.student("GET", "/submissions/mine").json(),
            "xlsx": [
                [list(row) for row in sheet.iter_rows(values_only=True)]
                for sheet in load_workbook(BytesIO(export.content)).worksheets
            ],
        }

    def class_score(self) -> float | None:
        [row] = self.teacher("GET", f"/courses/{COURSE}").json()["grades"]
        return row["overall_score"]

    # ─── Sinh viên ────────────────────────────────────────────────────────

    def submit(self, problem_path: str, code: str) -> dict:
        """Nộp, cho chấm ở đúng hàng đợi rồi đọc kết quả như giao diện."""
        practice = problem_path.startswith("/practice/")
        queue, other = self.practice_queue, self.class_queue
        if not practice:
            queue, other = other, queue
        accepted = self.student(
            "POST", f"{problem_path}/submissions", expect=202,
            json={"language": "python", "code": code},
        ).json()
        assert accepted["status"] == "pending"
        assert (len(queue.jobs), len(other.jobs)) == (1, 0)
        queue.run_all()
        return self.student("GET", f"/submissions/{accepted['submission_id']}/result").json()

    def practise(self, problem_id: int, code: str = CORRECT) -> str:
        return self.submit(f"/practice/problems/{problem_id}", code)["status"]

    def roadmap(self) -> tuple[list[tuple], int | None]:
        """(trạng thái, cách qua, số bài bắt buộc đã giải) của từng chặng, và chặng hiện tại."""
        body = self.student("GET", "/practice/roadmap").json()
        return [
            (stage["status"], stage["passed_via"], stage["required_solved"])
            for stage in body["stages"]
        ], body["current_stage_id"]


@pytest.fixture()
def flow(engine: Engine, monkeypatch) -> Iterator[Flow]:
    with Session(engine) as session:
        for name, role_id, student_code in (
            ("admin", Role.ADMIN, None),
            ("teacher", Role.TEACHER, None),
            ("student", Role.STUDENT, "6451071001"),
        ):
            session.add(User(
                full_name=name, email=f"{name}@example.com", student_code=student_code,
                hashed_password=hash_password(PASSWORD), role_id=role_id,
                must_change_password=False,
            ))
        session.commit()

    def new_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    class_queue, practice_queue = ManualQueue(), ManualQueue()
    monkeypatch.setattr(judge_service, "engine", engine)
    monkeypatch.setattr(grading_queue, "engine", engine)  # không để lọt sang DB trong .env
    monkeypatch.setattr(judge_service, "Judge0Client", FakeJudge0)
    monkeypatch.setattr(grading_queue, "_get_executor", lambda: class_queue)
    monkeypatch.setattr(grading_queue, "_get_practice_executor", lambda: practice_queue)
    app.dependency_overrides[get_session] = new_session
    try:
        with TestClient(app) as client:
            yield Flow(client, class_queue, practice_queue)
    finally:
        app.dependency_overrides.clear()


def test_student_unlocks_next_stage_without_touching_class_grades(flow: Flow):
    first_id, first = flow.publish_stage("Mảng")
    second_id, second = flow.publish_stage("Bảng băm")
    # Bài trên lớp là bản sao của chính một bài trong chặng 1, mới đúng 1/10 testcase
    class_problem = flow.open_class(first[0])
    assert flow.submit(class_problem, MOSTLY_WRONG)["status"] == "wrong_answer"
    assert flow.class_score() == 1.0
    class_before = flow.class_views()

    assert flow.roadmap() == ([("unlocked", None, 0), ("locked", None, 0)], first_id)
    locked = flow.student("GET", f"/practice/stages/{second_id}", expect=403)
    assert locked.json()["error_code"] == "STAGE_LOCKED"
    flow.student("GET", f"/practice/problems/{second[0]}", expect=404)

    # 2 luyện tay + 2 vận dụng: đã đủ số bài vận dụng, chỉ còn thiếu mức 80% (5/6)
    last, *solved = first[2], *first[:2], *first[3:5]
    assert [flow.practise(problem_id) for problem_id in solved] == ["accepted"] * 4
    assert flow.practise(last, MOSTLY_WRONG) == "wrong_answer"
    assert flow.roadmap() == ([("unlocked", None, 4), ("locked", None, 0)], first_id)

    assert flow.practise(last) == "accepted"

    assert flow.roadmap() == ([("passed", "completed", 5), ("unlocked", None, 0)], second_id)
    stage = flow.student("GET", f"/practice/stages/{second_id}").json()
    assert [problem["problem_id"] for problem in stage["problems"]] == second
    assert flow.practise(second[0]) == "accepted"
    assert flow.student("GET", "/practice/submissions").json()["total"] == 7

    assert flow.class_views() == class_before


def test_solving_the_class_copy_advances_the_roadmap(flow: Flow):
    stage_id, problems = flow.publish_stage("Mảng")
    source_id = problems[0]
    class_problem = flow.open_class(source_id)
    assert flow.roadmap() == ([("unlocked", None, 0)], stage_id)
    assert flow.student("GET", f"/practice/problems/{source_id}").json()["complexity"] is None

    result = flow.submit(class_problem, CORRECT)

    assert (result["status"], result["passed_count"], result["total_testcases"]) == (
        "accepted", 10, 10,
    )
    assert flow.roadmap() == ([("unlocked", None, 1)], stage_id)
    source = flow.student("GET", f"/practice/problems/{source_id}").json()
    assert (source["solved"], source["complexity"]) == (True, "O(1)")
    # Bài nộp chỉ thuộc về lớp, và luyện tập sau đó không đổi điểm
    assert flow.student("GET", "/practice/submissions").json()["total"] == 0
    assert flow.class_score() == 10.0
    class_before = flow.class_views()
    assert flow.practise(source_id, MOSTLY_WRONG) == "wrong_answer"
    assert flow.class_views() == class_before
    assert flow.roadmap() == ([("unlocked", None, 1)], stage_id)
