"""API lộ trình của sinh viên: danh sách chặng, trạng thái, tiến độ và chi tiết một chặng.

Quyền truy cập đã có ở ``test_practice_access.py``; luật mở/qua chặng ở ``test_progress.py``.
"""

import pytest
from sqlmodel import Session

from app.core.dependencies import Role, get_current_user
from app.main import app
from app.models import Problem, RoadmapStage, User
from app.modules.practice import roadmap_service
from app.modules.tags import service as tag_service
from tests.support.fixtures.builders import (
    make_course,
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

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.db_fixtures",
)

ROADMAP = "/practice/roadmap"
SUMMARY_FIELDS = {
    "stage_id", "position", "title_vi", "title_en", "summary_vi", "summary_en", "status",
    "passed_via", "required_total", "required_solved", "apply_solved",
}


@pytest.fixture()
def student(session: Session) -> User:
    user = make_user(session, "6451000001", Role.STUDENT)
    session.commit()
    return user


@pytest.fixture()
def api(client, student):
    """Client đã đăng nhập sinh viên (``client`` xoá dependency_overrides khi kết thúc)."""
    app.dependency_overrides[get_current_user] = lambda: student
    return client


def _stage(
    session: Session, position: int, *, practice: int = 3, apply: int = 3, challenge: int = 0,
    **overrides,
) -> tuple[RoadmapStage, dict[str, list[Problem]]]:
    """Chặng có đủ bài ngân hàng; trả về chặng và các bài theo từng phần."""
    stage = make_stage(session, position, **overrides)
    problems: dict[str, list[Problem]] = {}
    for section, count in (("practice", practice), ("apply", apply), ("challenge", challenge)):
        problems[section] = [
            make_problem(session, title=f"{position}-{section}-{index}") for index in range(count)
        ]
        for index, problem in enumerate(problems[section], start=1):
            make_stage_item(session, stage, problem, section, index)
    session.commit()
    return stage, problems


def _solve(session: Session, student: User, problems: list[Problem]) -> None:
    for problem in problems:
        make_solve(session, student, problem)
    session.commit()


def _get(api, url: str) -> dict:
    response = api.get(url)
    assert response.status_code == 200, response.text
    return response.json()


def _assert_error(response, status_code: int, error_code: str) -> None:
    assert response.status_code == status_code
    assert response.json()["error_code"] == error_code


def _progress(stage: dict) -> tuple:
    return (
        stage["status"], stage["passed_via"],
        stage["required_total"], stage["required_solved"], stage["apply_solved"],
    )


# ---------- GET /practice/roadmap ----------
def test_roadmap_without_any_stage_is_empty(api):
    assert _get(api, ROADMAP) == {"stages": [], "current_stage_id": None}


def test_roadmap_with_only_draft_stages_is_empty(api, session):
    _stage(session, 1, status="draft")

    assert _get(api, ROADMAP) == {"stages": [], "current_stage_id": None}


def test_first_visit_opens_first_published_stage_and_hides_drafts(api, session):
    _stage(session, 1, status="draft")
    third, _ = _stage(session, 3)
    second, _ = _stage(session, 2, summary_vi="Tóm tắt", summary_en="Summary")

    body = _get(api, ROADMAP)

    # Theo position, không theo stage_id
    assert [stage["stage_id"] for stage in body["stages"]] == [second.stage_id, third.stage_id]
    assert body["stages"][0] == {
        "stage_id": second.stage_id, "position": 2, "title_vi": "Chặng 2", "title_en": "Stage 2",
        "summary_vi": "Tóm tắt", "summary_en": "Summary", "status": "unlocked", "passed_via": None,
        "required_total": 6, "required_solved": 0, "apply_solved": 0,
    }
    assert body["stages"][1]["status"] == "locked"
    assert body["current_stage_id"] == second.stage_id


def test_three_statuses_and_counts(api, session, student):
    _, first = _stage(session, 1, challenge=1)
    second, second_problems = _stage(session, 2, practice=4, challenge=2)
    _, third = _stage(session, 3)
    _solve(session, student, first["practice"] + first["apply"][:2])
    _solve(session, student, (
        second_problems["practice"][:2] + second_problems["apply"][:1] + second_problems["challenge"]
    ))
    # Đã giải bài của chặng còn khoá: chặng vẫn khoá nhưng số đếm vẫn đúng
    _solve(session, student, third["practice"][:1])

    body = _get(api, ROADMAP)

    assert [_progress(stage) for stage in body["stages"]] == [
        ("passed", "completed", 6, 5, 2),
        ("unlocked", None, 7, 3, 1),  # hai bài thử thách đã giải không được tính
        ("locked", None, 6, 1, 0),
    ]
    assert body["current_stage_id"] == second.stage_id


def test_skipped_stage(api, session, student):
    _, problems = _stage(session, 1)
    _solve(session, student, problems["apply"])

    assert _progress(_get(api, ROADMAP)["stages"][0]) == ("passed", "skipped", 6, 3, 3)


def test_current_stage_is_null_when_everything_is_passed(api, session, student):
    for position in (1, 2):
        _solve(session, student, _stage(session, position)[1]["apply"])

    body = _get(api, ROADMAP)

    assert [stage["status"] for stage in body["stages"]] == ["passed", "passed"]
    assert body["current_stage_id"] is None


def test_current_stage_is_last_unlocked_when_a_stage_is_inserted(api, session, student):
    first, problems = _stage(session, 1)
    last, _ = _stage(session, 3)
    _solve(session, student, problems["apply"])
    assert _get(api, ROADMAP)["current_stage_id"] == last.stage_id

    inserted, _ = _stage(session, 2)
    body = _get(api, ROADMAP)

    assert {stage["stage_id"]: stage["status"] for stage in body["stages"]} == {
        first.stage_id: "passed", inserted.stage_id: "unlocked", last.stage_id: "unlocked",
    }
    assert body["current_stage_id"] == last.stage_id


def test_published_stage_without_items_has_zero_counts(api, session):
    make_stage(session, 1)
    session.commit()

    assert _progress(_get(api, ROADMAP)["stages"][0]) == ("unlocked", None, 0, 0, 0)


def test_solves_outside_the_stage_are_not_counted(api, session, student):
    _stage(session, 1)
    _, draft = _stage(session, 2, status="draft")
    teacher = make_user(session, "GV001", Role.TEACHER)
    lesson = make_lesson(session, make_course(session, teacher, "C1"))
    _solve(session, student, [
        *draft["apply"], make_problem(session, title="Ngoài lộ trình"), make_problem(session, lesson),
    ])

    assert _progress(_get(api, ROADMAP)["stages"][0]) == ("unlocked", None, 6, 0, 0)


def test_other_students_progress_is_not_leaked(api, session, student):
    stage, problems = _stage(session, 1)
    other = make_user(session, "6451000002", Role.STUDENT)
    _solve(session, other, problems["practice"] + problems["apply"])
    roadmap_service.get_roadmap(session, other)  # ghi cả student_stage của người kia

    assert _progress(_get(api, ROADMAP)["stages"][0]) == ("unlocked", None, 6, 0, 0)
    detail = _get(api, f"/practice/stages/{stage.stage_id}")
    assert not any(problem["solved"] for problem in detail["problems"])


def test_roadmap_catches_up_from_accepted_submissions(api, session, student):
    """Lần ghi tiến độ khi chấm bị lỗi được bù ngay ở lần mở trang này."""
    _, problems = _stage(session, 1)
    second, _ = _stage(session, 2)
    for problem in problems["apply"]:
        make_submission(session, problem, student, status="accepted")
    session.commit()

    body = _get(api, ROADMAP)

    assert _progress(body["stages"][0]) == ("passed", "skipped", 6, 3, 3)
    assert body["current_stage_id"] == second.stage_id


def test_disabled_problem_still_counts_like_the_pass_rule(api, session, student):
    _, problems = _stage(session, 1)
    for problem in problems["practice"] + problems["apply"]:
        problem.practice_enabled = False
    _solve(session, student, problems["practice"] + problems["apply"][:2])

    assert _progress(_get(api, ROADMAP)["stages"][0]) == ("passed", "completed", 6, 5, 2)


def test_roadmap_does_not_return_reading(api, session):
    _stage(session, 1)

    assert set(_get(api, ROADMAP)["stages"][0]) == SUMMARY_FIELDS


def test_query_count_does_not_grow_with_stages(session, engine, student):
    def measure() -> int:
        roadmap_service.get_roadmap(session, student)  # lần đầu có ghi
        user_id = student.user_id  # nạp lại đối tượng đã expire, để phép đo không lẫn câu này
        assert user_id
        with count_queries(engine) as queries:
            roadmap_service.get_roadmap(session, student)
        return queries.count

    for position in (1, 2):
        _solve(session, student, _stage(session, position)[1]["apply"])
    with_two_stages = measure()
    for position in range(3, 7):
        _solve(session, student, _stage(session, position)[1]["apply"])
    with_six_stages = measure()

    assert with_six_stages == with_two_stages


# ---------- GET /practice/stages/{stage_id} ----------
def test_stage_detail(api, session, student):
    stage, problems = _stage(
        session, 1, practice=1, apply=1, challenge=1, reading_vi="# Mảng", reading_en="# Array"
    )
    array, string = tag_service.resolve_tags(session, ["array", "string"])
    tag_service.set_problem_tags(session, problems["practice"][0].problem_id, [string, array])
    _solve(session, student, problems["practice"] + problems["challenge"])

    body = _get(api, f"/practice/stages/{stage.stage_id}")

    assert set(body) == SUMMARY_FIELDS | {"reading_vi", "reading_en", "problems"}
    assert (body["reading_vi"], body["reading_en"]) == ("# Mảng", "# Array")
    assert _progress(body) == ("unlocked", None, 2, 1, 0)
    assert [(item["title"], item["section"], item["solved"]) for item in body["problems"]] == [
        ("1-practice-0", "practice", True),
        ("1-apply-0", "apply", False),
        ("1-challenge-0", "challenge", True),
    ]
    assert body["problems"][0]["tags"] == [
        {"slug": tag.slug, "name_vi": tag.name_vi, "name_en": tag.name_en}
        for tag in sorted((array, string), key=lambda tag: tag.sort_order)
    ]
    assert body["problems"][1]["tags"] == []


def test_stage_query_count_does_not_grow_with_problems(session, engine, student):
    small, small_problems = _stage(session, 1)
    large, large_problems = _stage(session, 2, practice=9, apply=9, challenge=3)
    array = tag_service.resolve_tags(session, ["array"])
    for problems in (small_problems, large_problems):
        for problem in (item for section in problems.values() for item in section):
            tag_service.set_problem_tags(session, problem.problem_id, array)
        _solve(session, student, problems["apply"])
    user_id, stage_ids = student.user_id, [small.stage_id, large.stage_id]
    roadmap_service.get_roadmap(session, student)  # lần đầu có ghi

    def measure(stage_id: int) -> tuple[int, int]:
        # Session mới như request thật, không có đối tượng nào nạp sẵn
        with Session(engine) as fresh:
            user = fresh.get(User, user_id)
            with count_queries(engine) as queries:
                detail = roadmap_service.get_stage(fresh, stage_id, user)
        return len(detail.problems), queries.count

    (few, small_count), (many, large_count) = (measure(stage_id) for stage_id in stage_ids)

    assert (few, many) == (6, 21)
    assert large_count == small_count


def test_stage_problems_do_not_leak_hint_complexity_or_testcases(api, session):
    stage, problems = _stage(session, 1, practice=1, apply=0)
    problem = problems["practice"][0]
    problem.hint, problem.complexity = "GOI-Y-BI-MAT", "O(BI-MAT)"
    make_testcase(session, problem, input_value="[[987654321],1]")
    session.commit()

    response = api.get(f"/practice/stages/{stage.stage_id}")

    assert response.status_code == 200
    assert set(response.json()["problems"][0]) == {
        "problem_id", "title", "level", "section", "solved", "tags",
    }
    assert "BI-MAT" not in response.text
    assert "987654321" not in response.text


def test_stage_problems_are_ordered_by_section_then_position(api, session):
    stage = make_stage(session, 1)
    for title, section, position in (
        ("C1", "challenge", 1), ("A2", "apply", 2), ("P2", "practice", 5),
        ("A1", "apply", 1), ("P1", "practice", 3),
    ):
        make_stage_item(session, stage, make_problem(session, title=title), section, position)
    session.commit()

    body = _get(api, f"/practice/stages/{stage.stage_id}")

    assert [item["title"] for item in body["problems"]] == ["P1", "P2", "A1", "A2", "C1"]


def test_stage_without_items(api, session):
    stage = make_stage(session, 1)
    session.commit()

    assert _get(api, f"/practice/stages/{stage.stage_id}")["problems"] == []


def test_first_stage_opens_directly_without_visiting_roadmap(api, session):
    stage, _ = _stage(session, 1)

    assert _get(api, f"/practice/stages/{stage.stage_id}")["status"] == "unlocked"


def test_passed_stage_can_still_be_opened(api, session, student):
    stage, problems = _stage(session, 1)
    _solve(session, student, problems["apply"])

    body = _get(api, f"/practice/stages/{stage.stage_id}")

    assert _progress(body) == ("passed", "skipped", 6, 3, 3)


def test_locked_stage_is_forbidden_until_previous_is_passed(api, session, student):
    _, problems = _stage(session, 1)
    second, _ = _stage(session, 2, reading_vi="NOI-DUNG-KHOA")
    url = f"/practice/stages/{second.stage_id}"

    response = api.get(url)
    _assert_error(response, 403, "STAGE_LOCKED")
    assert "NOI-DUNG-KHOA" not in response.text

    _solve(session, student, problems["apply"])
    assert _get(api, url)["status"] == "unlocked"


def test_unknown_stage_is_not_found(api):
    _assert_error(api.get("/practice/stages/999"), 404, "NOT_FOUND")


def test_draft_stage_is_not_found_even_if_already_opened(api, session):
    stage, _ = _stage(session, 1)
    url = f"/practice/stages/{stage.stage_id}"
    assert _get(api, url)["status"] == "unlocked"

    stage.status = "draft"
    session.commit()

    _assert_error(api.get(url), 404, "NOT_FOUND")
