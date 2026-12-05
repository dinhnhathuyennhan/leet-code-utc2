"""Integration: quản lý testcase qua HTTP (bài trong buổi học và đề ngân hàng).

Gọi route thật qua TestClient để kiểm tra router + phân quyền + service ghép lại đúng:
thêm / sửa / xoá testcase, upload file thay cả bộ, khoá sau khi đã có bài nộp.
"""

import json

import pytest

from app.core.dependencies import get_current_user
from app.main import app

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.testcase_fixtures",
)


@pytest.fixture
def login_as():
    def _login(user):
        app.dependency_overrides[get_current_user] = lambda: user

    return _login


@pytest.fixture
def base_url(testcase_course, testcase_lesson, testcase_problem):
    return (
        f"/courses/{testcase_course.course_id}/lessons/{testcase_lesson.lesson_id}"
        f"/problems/{testcase_problem.problem_id}/testcases"
    )


def _cases(count: int = 10, samples: int = 3) -> list[dict]:
    return [
        {"input": [i, i + 1], "expected_output": 2 * i + 1, "is_sample": i < samples}
        for i in range(count)
    ]


def _upload(client, base_url: str, content: bytes, filename: str = "testcases.json"):
    return client.post(
        f"{base_url}/upload", files={"file": (filename, content, "application/json")}
    )


class TestLessonProblemTestcases:
    def test_teacher_adds_updates_and_deletes_a_testcase(
        self, client, login_as, base_url, testcase_teacher, testcase_problem
    ):
        login_as(testcase_teacher)

        added = client.post(base_url, json={"input": [4, 5], "expected_output": 9})
        assert added.status_code == 200
        assert added.json()["total_number_testcase"] == 1
        testcase_id = added.json()["testcases"][0]["id"]

        updated = client.patch(f"{base_url}/{testcase_id}", json={"expected_output": 10})
        assert updated.status_code == 200
        assert updated.json()["testcases"][0]["expected_output"] == 10

        client.post(base_url, json={"input": [1, 1], "expected_output": 2})
        deleted = client.delete(f"{base_url}/{testcase_id}")
        assert deleted.status_code == 204
        detail = client.get(base_url.removesuffix("/testcases"))
        assert detail.json()["total_number_testcase"] == 1

    def test_upload_replaces_the_whole_set(
        self, client, login_as, base_url, testcase_teacher, testcase_problem, testcase_factory
    ):
        testcase_factory(testcase_problem)
        login_as(testcase_teacher)

        response = _upload(client, base_url, json.dumps({"testcases": _cases()}).encode())

        assert response.status_code == 200
        body = response.json()
        assert body["total_number_testcase"] == 10
        assert sum(case["is_sample"] for case in body["testcases"]) == 3

    @pytest.mark.parametrize(
        "content",
        [
            b"{not json",
            json.dumps(_cases(count=5)).encode(),          # dưới 10 testcase
            json.dumps(_cases(samples=1)).encode(),        # thiếu testcase mẫu
            json.dumps([{"input": "1 2", "expected_output": "3",
                         "input_type": "stdin", "expected_output_type": "stdout"}] * 10).encode(),
        ],
        ids=["invalid-json", "too-few", "too-few-samples", "stdin-for-function-problem"],
    )
    def test_invalid_upload_is_rejected_and_keeps_old_set(
        self, client, login_as, base_url, testcase_teacher, testcase_problem, testcase_factory,
        content,
    ):
        old = testcase_factory(testcase_problem)
        login_as(testcase_teacher)

        response = _upload(client, base_url, content)

        assert response.status_code == 422
        cases = client.get(base_url).json()
        assert [case["id"] for case in cases["testcases"]] == [old.testcase_id]

    def test_student_and_other_teacher_cannot_change_testcases(
        self, client, login_as, base_url, testcase_student, testcase_other_teacher
    ):
        login_as(testcase_student)
        assert client.post(base_url, json={"input": [1], "expected_output": 1}).status_code == 403

        login_as(testcase_other_teacher)
        assert client.post(base_url, json={"input": [1], "expected_output": 1}).status_code == 403
        assert _upload(client, base_url, json.dumps(_cases()).encode()).status_code == 403

    def test_testcases_are_locked_after_first_submission(
        self, client, login_as, base_url, testcase_teacher, testcase_student, testcase_problem,
        testcase_factory, testcase_submission_factory,
    ):
        case = testcase_factory(testcase_problem)
        testcase_submission_factory(testcase_problem, testcase_student)
        login_as(testcase_teacher)

        assert client.post(base_url, json={"input": [1], "expected_output": 1}).status_code == 409
        assert client.patch(f"{base_url}/{case.testcase_id}", json={"expected_output": 5}).status_code == 409
        assert client.delete(f"{base_url}/{case.testcase_id}").status_code == 409
        assert _upload(client, base_url, json.dumps(_cases()).encode()).status_code == 409


class TestBankProblemTestcases:
    def test_admin_manages_bank_testcases_and_teacher_is_forbidden(
        self, client, login_as, testcase_admin, testcase_teacher, testcase_problem_factory
    ):
        bank_problem = testcase_problem_factory()
        url = f"/problems/{bank_problem.problem_id}/testcases"

        login_as(testcase_teacher)
        assert client.post(url, json={"input": [1, 2], "expected_output": 3}).status_code == 403

        login_as(testcase_admin)
        added = client.post(url, json={"input": [1, 2], "expected_output": 3})
        assert added.status_code == 200
        assert added.json()["total_number_testcase"] == 1

        stdin_case = {"input": "1 2", "expected_output": "3",
                      "input_type": "stdin", "expected_output_type": "stdout"}
        assert client.post(url, json=stdin_case).status_code == 422
