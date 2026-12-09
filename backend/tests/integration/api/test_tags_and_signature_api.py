"""API mới của chế độ chấm theo chữ ký: ``GET /tags``, ``POST /problems/signature/preview``,
lọc ``GET /problems?tag=`` và chữ ký/tag trong chi tiết buổi học."""

import importlib.util
from pathlib import Path

import pytest
from sqlmodel import select

from app.core.dependencies import get_current_user
from app.main import app
from app.models import Tag
from app.modules.tags import service as tag_service
from app.modules.tags.catalog import TAGS_V1

pytest_plugins = (
    "tests.support.fixtures.problem_fixtures",
    "tests.support.fixtures.api_fixtures",
)

ALL_LANGUAGES = ["python", "javascript", "c", "cpp", "java"]
TWO_SUM = {
    "function_name": "twoSum",
    "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
    "return_type": "int[]",
}


def _login(user) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


# ---------- GET /tags ----------


def test_every_logged_in_role_lists_tags_in_sort_order(client, problem_admin, problem_teacher, problem_student):
    for user in (problem_admin, problem_teacher, problem_student):
        _login(user)
        response = client.get("/tags")
        assert response.status_code == 200
        body = response.json()
        assert [tag["slug"] for tag in body] == [slug for slug, _, _ in TAGS_V1]
        assert body[0] == {"slug": "array", "name_vi": "Mảng", "name_en": "Array"}


def test_tags_require_login(client):
    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/tags").status_code == 401


def test_migration_seeds_the_same_tag_list_as_the_catalog():
    """Migration giữ bản sao danh sách tag; hai bản phải khớp để DB thật và test giống nhau."""
    path = next(Path(__file__).resolve().parents[3].glob("alembic/versions/*_add_problem_signature_and_tags.py"))
    spec = importlib.util.spec_from_file_location("signature_tags_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.TAGS_V1 == TAGS_V1


# ---------- POST /problems/signature/preview ----------


def test_signature_preview_returns_starters_for_supported_languages(client, problem_teacher):
    _login(problem_teacher)

    response = client.post("/problems/signature/preview", json={"signature": TWO_SUM})

    assert response.status_code == 200
    body = response.json()
    assert body["supported_languages"] == ALL_LANGUAGES
    assert body["starter_codes"]["python"] == (
        "class Solution:\n"
        "    def twoSum(self, nums: List[int], target: int) -> List[int]:\n"
        "        \n"
    )
    assert "int* twoSum(int* nums, int numsSize, int target, int* returnSize)" in body["starter_codes"]["c"]


def test_signature_preview_with_any_type_only_offers_python_and_javascript(client, problem_admin):
    _login(problem_admin)
    signature = {"function_name": "f", "params": [{"name": "d", "type": "any"}], "return_type": "bool"}

    body = client.post("/problems/signature/preview", json={"signature": signature}).json()

    assert body["supported_languages"] == ["python", "javascript"]
    assert set(body["starter_codes"]) == {"python", "javascript"}


def test_signature_preview_reports_invalid_signature_position(client, problem_admin):
    _login(problem_admin)
    signature = {**TWO_SUM, "params": [TWO_SUM["params"][0], {"name": "target", "type": "int[][][]"}]}

    response = client.post("/problems/signature/preview", json={"signature": signature})

    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_FORMAT"
    assert response.json()["message"].startswith('signature.params[1].type: kiểu "int[][][]" không được hỗ trợ')


def test_signature_preview_is_forbidden_for_students(client, problem_student):
    _login(problem_student)
    assert client.post("/problems/signature/preview", json={"signature": TWO_SUM}).status_code == 403


# ---------- GET /problems?tag= ----------


@pytest.fixture
def tagged_problems(session, problem_factory):
    tags = {tag.slug: tag for tag in session.exec(select(Tag)).all()}
    arrays = problem_factory(None, title="Arrays")
    strings = problem_factory(None, title="Strings")
    plain = problem_factory(None, title="Plain")
    tag_service.set_problem_tags(session, arrays.problem_id, [tags["array"], tags["sorting"]])
    tag_service.set_problem_tags(session, strings.problem_id, [tags["string"]])
    session.commit()
    return arrays, strings, plain


def test_problem_list_filters_by_repeated_tag_query(client, problem_admin, tagged_problems):
    arrays, strings, plain = tagged_problems
    _login(problem_admin)

    body = client.get("/problems", params=[("tag", "array"), ("tag", "string")]).json()

    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [strings.problem_id, arrays.problem_id]
    assert [tag["slug"] for tag in body["items"][1]["tags"]] == ["array", "sorting"]
    assert body["items"][1]["supported_languages"] == ALL_LANGUAGES
    assert "grading_mode" not in body["items"][0]

    everything = client.get("/problems").json()
    assert everything["total"] == 3
    assert next(item for item in everything["items"] if item["id"] == plain.problem_id)["tags"] == []


def test_problem_list_rejects_unknown_tag(client, problem_admin, tagged_problems):
    _login(problem_admin)

    response = client.get("/problems", params={"tag": "nope"})

    assert response.status_code == 422
    assert response.json()["message"] == "Tag không tồn tại: nope"


# ---------- Chi tiết buổi học ----------


def test_lesson_detail_exercises_include_signature_tags_and_generated_starters(
    client, session, problem_teacher, problem_course, problem_lesson, problem_factory,
):
    problem = problem_factory(problem_lesson)
    tag_service.set_problem_tags(
        session, problem.problem_id, tag_service.resolve_tags(session, ["array"])
    )
    session.commit()
    _login(problem_teacher)

    response = client.get(f"/courses/{problem_course.course_id}/lessons/{problem_lesson.lesson_id}")

    assert response.status_code == 200, response.text
    [exercise] = response.json()["exercises"]
    assert exercise["signature"]["function_name"] == "two_sum"
    assert [tag["slug"] for tag in exercise["tags"]] == ["array"]
    assert exercise["supported_languages"] == ALL_LANGUAGES
    assert set(exercise["starter_codes"]) == set(ALL_LANGUAGES)
    assert exercise["starter_code"] == exercise["starter_codes"]["python"]
