"""API quản lý lộ trình luyện tập của Admin: chặng, danh sách bài, công bố, tình trạng.

Quyền truy cập đã có ở ``test_practice_access.py``.
"""

import pytest
from sqlalchemy import event, update
from sqlalchemy.dialects import postgresql
from sqlmodel import Session, select

from app.core.dependencies import Role, get_current_user
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import now_utc
from app.main import app
from app.models import Problem, ProblemSolve, RoadmapItem, RoadmapStage, StudentStage
from app.modules.practice import admin_service
from app.modules.practice.schemas import (
    StageCreateRequest,
    StageItemsRequest,
    StageReorderRequest,
    StageUpdateRequest,
)
from tests.support.fixtures.builders import (
    make_course,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_testcase,
    make_user,
)
from tests.support.query_counter import count_queries

pytest_plugins = (
    "tests.support.fixtures.api_fixtures",
    "tests.support.fixtures.db_fixtures",
)

STAGES = "/admin/roadmap/stages"
FULL_SECTIONS = ["practice"] * 3 + ["apply"] * 3


@pytest.fixture()
def admin(session):
    user = make_user(session, "admin", Role.ADMIN)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return user


@pytest.fixture()
def api(client, admin):
    """Client đã đăng nhập Admin (``client`` xoá dependency_overrides khi kết thúc)."""
    app.dependency_overrides[get_current_user] = lambda: admin
    return client


def _bank(session: Session, title: str = "Bài", **overrides):
    problem = make_problem(session, title=title, **{"total_number_testcase": 10, **overrides})
    if problem.total_number_testcase:
        make_testcase(session, problem)
    return problem


def _fill(session: Session, stage: RoadmapStage, sections=FULL_SECTIONS) -> list:
    problems = []
    for index, section in enumerate(sections, start=1):
        problem = _bank(session, f"Bài {stage.position}.{index}")
        make_stage_item(session, stage, problem, section, index)
        problems.append(problem)
    return problems


def _full_stage(session: Session, position: int = 1, **overrides):
    stage = make_stage(session, position, **overrides)
    problems = _fill(session, stage)
    session.commit()
    return stage, problems


def _payload(problems, sections=FULL_SECTIONS) -> dict:
    return {"items": [
        {"problem_id": problem.problem_id, "section": section}
        for problem, section in zip(problems, sections, strict=True)
    ]}


def _issue(code, current=None, required=None, problem_id=None) -> dict:
    return {"code": code, "current": current, "required": required, "problem_id": problem_id}


def _positions(session: Session) -> list[tuple[int, int]]:
    session.expire_all()
    return list(session.exec(
        select(RoadmapStage.stage_id, RoadmapStage.position).order_by(RoadmapStage.position)
    ).all())


def _items(session: Session, stage_id: int) -> list[tuple[int, str, int]]:
    session.expire_all()
    return list(session.exec(
        select(RoadmapItem.problem_id, RoadmapItem.section, RoadmapItem.position)
        .where(RoadmapItem.stage_id == stage_id)
        .order_by(RoadmapItem.position)
    ).all())


def _open_stage(session: Session, student, stage) -> None:
    session.add(StudentStage(
        student_id=student.user_id, stage_id=stage.stage_id, unlocked_at=now_utc()
    ))
    session.commit()


# ---------- Chặng không tồn tại ----------


@pytest.mark.parametrize(("method", "suffix", "body"), [
    ("PATCH", "", {"title_vi": "Mới"}),
    ("DELETE", "", None),
    ("PUT", "/items", {"items": []}),
    ("POST", "/publish", None),
    ("POST", "/unpublish", None),
])
def test_unknown_stage_returns_404(api, method, suffix, body):
    response = api.request(method, f"{STAGES}/999{suffix}", json=body)

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


# ---------- Danh sách ----------


def test_list_is_empty_without_stages(api):
    response = api.get(STAGES)

    assert (response.status_code, response.json()) == (200, [])


def test_list_orders_stages_and_items_by_position(api, session):
    second = make_stage(session, 2, status="draft")
    first = make_stage(session, 1)
    late, early = _bank(session, "Sau"), _bank(session, "Trước", level="medium")
    make_stage_item(session, first, late, "apply", 2)
    make_stage_item(session, first, early, "practice", 1)
    session.commit()

    body = api.get(STAGES).json()

    assert [stage["stage_id"] for stage in body] == [first.stage_id, second.stage_id]
    assert [stage["status"] for stage in body] == ["published", "draft"]
    assert body[0]["items"] == [
        {"problem_id": early.problem_id, "title": "Trước", "level": "medium",
         "section": "practice", "practice_enabled": True, "total_number_testcase": 10},
        {"problem_id": late.problem_id, "title": "Sau", "level": "easy",
         "section": "apply", "practice_enabled": True, "total_number_testcase": 10},
    ]
    assert body[1]["items"] == []


@pytest.mark.parametrize("function", [admin_service.list_stages, admin_service.get_health])
def test_query_count_does_not_grow_with_stages(session, engine, function):
    _full_stage(session, 1)
    session.expunge_all()
    with count_queries(engine) as one_stage:
        function(session)
    for position in range(2, 7):
        _full_stage(session, position)
    session.expunge_all()

    with count_queries(engine) as six_stages:
        assert function(session)

    assert six_stages.count == one_stage.count


# ---------- publish_issues ----------


def test_empty_stage_reports_every_missing_part(api, session):
    make_stage(session, 1, status="draft", reading_vi="", reading_en=" \n ")
    session.commit()

    assert api.get(STAGES).json()[0]["publish_issues"] == [
        _issue("MISSING_PRACTICE", 0, 3),
        _issue("MISSING_APPLY", 0, 3),
        _issue("MISSING_READING_VI"),
        _issue("MISSING_READING_EN"),
    ]


def test_issue_reports_current_and_required_counts(api, session):
    stage = make_stage(session, 1, status="draft")
    _fill(session, stage, ["practice"] * 3 + ["apply"] * 2 + ["challenge"] * 3)
    session.commit()

    assert api.get(STAGES).json()[0]["publish_issues"] == [_issue("MISSING_APPLY", 2, 3)]


def test_disabled_and_untested_problems_are_reported_in_every_section(api, session):
    stage = make_stage(session, 1, status="draft")
    _fill(session, stage)
    disabled = _bank(session, "Tắt", practice_enabled=False)
    broken = _bank(session, "Hỏng", practice_enabled=False, total_number_testcase=0)
    make_stage_item(session, stage, disabled, "practice", 7)
    make_stage_item(session, stage, broken, "challenge", 8)
    session.commit()

    assert api.get(STAGES).json()[0]["publish_issues"] == [
        _issue("PROBLEM_DISABLED", problem_id=disabled.problem_id),
        _issue("PROBLEM_DISABLED", problem_id=broken.problem_id),
        _issue("PROBLEM_NO_TESTCASE", problem_id=broken.problem_id),
    ]


def test_complete_stage_has_no_issues(api, session):
    _full_stage(session, status="draft")

    assert api.get(STAGES).json()[0]["publish_issues"] == []


# ---------- Tạo ----------


def test_create_appends_draft_at_the_end(api, session):
    first = api.post(STAGES, json={"title_vi": " Mảng ", "title_en": "Array"})
    second = api.post(STAGES, json={
        "title_vi": "Bảng băm", "title_en": "Hash table", "summary_vi": "Tóm tắt",
        "summary_en": "Summary", "reading_vi": "Đọc", "reading_en": "Read",
    })

    assert (first.status_code, second.status_code) == (201, 201)
    assert (first.json()["title_vi"], first.json()["position"]) == ("Mảng", 1)
    body = second.json()
    assert (body["position"], body["status"], body["items"]) == (2, "draft", [])
    assert (body["summary_vi"], body["reading_en"]) == ("Tóm tắt", "Read")
    assert [issue["code"] for issue in body["publish_issues"]] == ["MISSING_PRACTICE", "MISSING_APPLY"]
    assert _positions(session) == [(first.json()["stage_id"], 1), (body["stage_id"], 2)]


# ---------- Sửa ----------


def test_update_changes_only_sent_fields(api, session):
    stage = make_stage(session, 1, status="draft", summary_vi="Cũ", summary_en="Old")
    session.commit()

    response = api.patch(f"{STAGES}/{stage.stage_id}", json={"title_vi": "Mới", "summary_vi": ""})

    assert response.status_code == 200
    body = response.json()
    assert (body["title_vi"], body["title_en"]) == ("Mới", "Stage 1")
    assert (body["summary_vi"], body["summary_en"], body["reading_vi"]) == ("", "Old", "Bài đọc")


def test_update_treats_null_text_as_unchanged(api, session):
    stage, _ = _full_stage(session, summary_vi="Tóm tắt", summary_en="Summary")
    fields = ("summary_vi", "summary_en", "reading_vi", "reading_en")

    response = api.patch(f"{STAGES}/{stage.stage_id}", json=dict.fromkeys(fields))

    assert response.status_code == 200
    assert [response.json()[field] for field in fields] == ["Tóm tắt", "Summary", "Bài đọc", "Reading"]


@pytest.mark.parametrize("field", ["reading_vi", "reading_en"])
def test_published_stage_cannot_lose_reading(api, session, field):
    stage, _ = _full_stage(session)

    response = api.patch(f"{STAGES}/{stage.stage_id}", json={"title_vi": "Mới", field: "  "})

    assert response.status_code == 409
    assert "bài đọc" in response.json()["message"]
    session.expire_all()
    assert (stage.title_vi, stage.reading_vi, stage.reading_en) == ("Chặng 1", "Bài đọc", "Reading")


def test_draft_stage_can_clear_reading(api, session):
    stage = make_stage(session, 1, status="draft")
    session.commit()

    response = api.patch(f"{STAGES}/{stage.stage_id}", json={"reading_vi": ""})

    assert (response.status_code, response.json()["reading_vi"]) == (200, "")


def test_published_stage_accepts_new_reading(api, session):
    stage, _ = _full_stage(session)

    response = api.patch(f"{STAGES}/{stage.stage_id}", json={"reading_vi": "Bản mới"})

    assert (response.status_code, response.json()["reading_vi"]) == (200, "Bản mới")
    assert response.json()["status"] == "published"


# ---------- Xoá ----------


def test_delete_draft_compacts_positions(api, session):
    first, second, third = (make_stage(session, position, status="draft") for position in (1, 2, 3))
    session.commit()
    first_id, second_id, third_id = first.stage_id, second.stage_id, third.stage_id

    response = api.delete(f"{STAGES}/{second_id}")

    assert response.status_code == 204
    assert _positions(session) == [(first_id, 1), (third_id, 2)]


def test_delete_published_stage_is_rejected(api, session):
    stage, _ = _full_stage(session)

    assert api.delete(f"{STAGES}/{stage.stage_id}").status_code == 409
    assert _positions(session) == [(stage.stage_id, 1)]


def test_delete_stage_opened_by_student_is_rejected(api, session):
    stage = make_stage(session, 1, status="draft")
    _open_stage(session, make_user(session, "student", Role.STUDENT), stage)

    assert api.delete(f"{STAGES}/{stage.stage_id}").status_code == 409
    assert _positions(session) == [(stage.stage_id, 1)]


def test_delete_frees_problems_for_other_stages(fk_session):
    """Khoá ngoại bật như PostgreSQL: xoá chặng kéo theo item nhưng giữ nguyên bài."""
    stage, problems = _full_stage(fk_session, status="draft")
    other = make_stage(fk_session, 2, status="draft")
    fk_session.commit()

    admin_service.delete_stage(fk_session, stage.stage_id)
    result = admin_service.replace_items(
        fk_session, other.stage_id, StageItemsRequest(**_payload(problems))
    )

    assert (result.position, len(result.items)) == (1, 6)


# ---------- Thay danh sách bài ----------


def test_replace_items_saves_list_order(api, session):
    stage = make_stage(session, 1, status="draft")
    problems = [_bank(session, f"Bài {index}") for index in range(3)]
    session.commit()
    ordered = [problems[2], problems[0], problems[1]]

    response = api.put(
        f"{STAGES}/{stage.stage_id}/items", json=_payload(ordered, ["apply", "practice", "challenge"])
    )

    assert response.status_code == 200
    assert [(item["title"], item["section"]) for item in response.json()["items"]] == [
        ("Bài 2", "apply"), ("Bài 0", "practice"), ("Bài 1", "challenge"),
    ]
    assert _items(session, stage.stage_id) == [
        (problems[2].problem_id, "apply", 1),
        (problems[0].problem_id, "practice", 2),
        (problems[1].problem_id, "challenge", 3),
    ]


def test_replace_items_accepts_partly_overlapping_list(api, session):
    stage, problems = _full_stage(session, status="draft")
    added = _bank(session, "Thêm")
    session.commit()

    response = api.put(
        f"{STAGES}/{stage.stage_id}/items",
        json=_payload([added, problems[1], problems[0]], ["practice", "apply", "practice"]),
    )

    assert response.status_code == 200
    assert _items(session, stage.stage_id) == [
        (added.problem_id, "practice", 1),
        (problems[1].problem_id, "apply", 2),
        (problems[0].problem_id, "practice", 3),
    ]


def test_draft_stage_can_be_emptied(api, session):
    stage, _ = _full_stage(session, status="draft")

    response = api.put(f"{STAGES}/{stage.stage_id}/items", json={"items": []})

    assert (response.status_code, response.json()["items"]) == (200, [])
    assert _items(session, stage.stage_id) == []


def test_replace_items_rejects_missing_and_course_problems(api, session):
    stage, problems = _full_stage(session, status="draft")
    course = make_course(session, make_user(session, "teacher", Role.TEACHER), "C1")
    in_course = make_problem(session, make_lesson(session, course), total_number_testcase=10)
    session.commit()
    before = _items(session, stage.stage_id)

    for bad_id in (in_course.problem_id, 9999):
        response = api.put(f"{STAGES}/{stage.stage_id}/items", json={"items": [
            {"problem_id": problems[0].problem_id, "section": "apply"},
            {"problem_id": bad_id, "section": "practice"},
        ]})
        assert response.status_code == 404
        assert str(bad_id) in response.json()["message"]
    assert _items(session, stage.stage_id) == before


def test_replace_items_names_the_stage_holding_the_problem(api, session):
    _, taken = _full_stage(session, 1, title_vi="Khởi động")
    stage = make_stage(session, 2, status="draft")
    session.commit()

    response = api.put(f"{STAGES}/{stage.stage_id}/items", json=_payload(taken[:1], ["practice"]))

    assert response.status_code == 409
    assert "Khởi động" in response.json()["message"]
    assert taken[0].title in response.json()["message"]
    assert _items(session, stage.stage_id) == []


@pytest.mark.parametrize("case", ["empty", "too_few", "disabled", "no_testcase"])
def test_published_stage_rejects_list_below_minimum(api, session, case):
    stage, problems = _full_stage(session)
    extra = _bank(
        session, "Thêm",
        practice_enabled=case != "disabled",
        total_number_testcase=0 if case == "no_testcase" else 10,
    )
    session.commit()
    before = _items(session, stage.stage_id)
    body = {
        "empty": {"items": []},
        "too_few": _payload(problems[:5], FULL_SECTIONS[:5]),
        "disabled": _payload([*problems, extra], [*FULL_SECTIONS, "challenge"]),
        "no_testcase": _payload([*problems, extra], [*FULL_SECTIONS, "challenge"]),
    }[case]

    response = api.put(f"{STAGES}/{stage.stage_id}/items", json=body)

    assert response.status_code == 409
    assert _items(session, stage.stage_id) == before


def test_replacing_published_items_keeps_student_progress(fk_session):
    session = fk_session
    stage, problems = _full_stage(session)
    student = make_user(session, "student", Role.STUDENT)
    make_solve(session, student, problems[0])
    _open_stage(session, student, stage)
    unlocked_at = session.exec(select(StudentStage.unlocked_at)).one()
    replacement = _bank(session, "Thay")
    session.commit()

    result = admin_service.replace_items(
        session, stage.stage_id, StageItemsRequest(**_payload([replacement, *problems[1:]]))
    )

    assert (result.status, result.items[0].title) == ("published", "Thay")
    session.expire_all()
    assert session.exec(select(ProblemSolve.problem_id)).all() == [problems[0].problem_id]
    assert session.exec(select(StudentStage.stage_id, StudentStage.unlocked_at)).all() == [
        (stage.stage_id, unlocked_at)
    ]


# ---------- Đổi thứ tự ----------


def test_reorder_applies_full_order(api, session):
    ids = [make_stage(session, position).stage_id for position in (1, 2, 3)]
    session.commit()
    order = [ids[2], ids[0], ids[1]]

    response = api.patch(f"{STAGES}/reorder", json={"order": order})

    assert response.status_code == 200
    assert [(stage["stage_id"], stage["position"]) for stage in response.json()] == list(
        zip(order, (1, 2, 3), strict=True)
    )
    assert _positions(session) == list(zip(order, (1, 2, 3), strict=True))


@pytest.mark.parametrize("build", [
    lambda ids: [],
    lambda ids: ids[:2],
    lambda ids: [*ids, 999],
    lambda ids: [ids[0], ids[1], 999],
    lambda ids: [*ids, ids[0]],
    lambda ids: [ids[0], ids[0], ids[1]],
], ids=["empty", "missing", "extra", "unknown", "duplicate", "duplicate_and_missing"])
def test_reorder_rejects_incomplete_or_wrong_order(api, session, build):
    ids = [make_stage(session, position).stage_id for position in (1, 2, 3)]
    session.commit()

    response = api.patch(f"{STAGES}/reorder", json={"order": build(ids)})

    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_FORMAT"
    assert _positions(session) == list(zip(ids, (1, 2, 3), strict=True))


def test_reorder_without_stages(api):
    assert api.patch(f"{STAGES}/reorder", json={"order": []}).json() == []
    assert api.patch(f"{STAGES}/reorder", json={"order": [1]}).status_code == 422


# ---------- Công bố, gỡ ----------


def test_publish_then_unpublish(api, session):
    stage, _ = _full_stage(session, status="draft")
    url = f"{STAGES}/{stage.stage_id}"

    published = api.post(f"{url}/publish")
    assert (published.status_code, published.json()["status"]) == (200, "published")

    unpublished = api.post(f"{url}/unpublish")
    assert (unpublished.status_code, unpublished.json()["status"]) == (200, "draft")
    assert len(unpublished.json()["items"]) == 6


def test_publish_incomplete_stage_explains_what_is_missing(api, session):
    stage = make_stage(session, 1, status="draft", reading_vi="", reading_en="")
    _fill(session, stage, ["practice", "apply", "apply"])
    broken = _bank(session, "Bài hỏng", practice_enabled=False, total_number_testcase=0)
    make_stage_item(session, stage, broken, "challenge", 4)
    session.commit()

    response = api.post(f"{STAGES}/{stage.stage_id}/publish")

    assert response.status_code == 409
    assert response.json() == {
        "error_code": "CONFLICT",
        "message": (
            "Chặng chưa đủ điều kiện công bố: cần ít nhất 3 bài luyện tay (hiện có 1); "
            "cần ít nhất 3 bài vận dụng (hiện có 2); thiếu bài đọc tiếng Việt; "
            "thiếu bài đọc tiếng Anh; bài 'Bài hỏng' đang tắt luyện tập; "
            "bài 'Bài hỏng' chưa có testcase"
        ),
    }
    session.expire_all()
    assert stage.status == "draft"


def test_publishing_twice_changes_nothing(api, session):
    """Chặng đã công bố thì không xét lại điều kiện, kể cả khi dữ liệu cũ còn thiếu."""
    stage = make_stage(session, 1)
    session.commit()

    response = api.post(f"{STAGES}/{stage.stage_id}/publish")

    assert (response.status_code, response.json()["status"]) == (200, "published")


def test_unpublishing_draft_changes_nothing(api, session):
    stage = make_stage(session, 1, status="draft")
    session.commit()

    response = api.post(f"{STAGES}/{stage.stage_id}/unpublish")

    assert (response.status_code, response.json()["status"]) == (200, "draft")


def test_unpublish_keeps_student_progress_and_blocks_delete(api, session):
    stage, _ = _full_stage(session)
    _open_stage(session, make_user(session, "student", Role.STUDENT), stage)

    assert api.post(f"{STAGES}/{stage.stage_id}/unpublish").status_code == 200
    assert len(session.exec(select(StudentStage)).all()) == 1
    with pytest.raises(ConflictError):
        admin_service.delete_stage(session, stage.stage_id)


# ---------- Loại khoá trên PostgreSQL ----------


@pytest.fixture()
def postgres_sql(engine):
    """Các câu ``SELECT`` service đã chạy, biên dịch sang PostgreSQL (SQLite bỏ mệnh đề khoá)."""
    statements: list[str] = []

    def record(conn, clauseelement, multiparams, params, execution_options):
        if getattr(clauseelement, "is_select", False):
            statements.append(str(clauseelement.compile(dialect=postgresql.dialect())))

    event.listen(engine, "before_execute", record)
    yield statements
    event.remove(engine, "before_execute", record)


@pytest.mark.parametrize("change", [
    lambda session, stage_id: admin_service.create_stage(
        session, StageCreateRequest(title_vi="Mới", title_en="New")
    ),
    lambda session, stage_id: admin_service.update_stage(
        session, stage_id, StageUpdateRequest(title_vi="Mới")
    ),
    lambda session, stage_id: admin_service.replace_items(
        session, stage_id, StageItemsRequest(items=[])
    ),
    lambda session, stage_id: admin_service.reorder_stages(
        session, StageReorderRequest(order=[stage_id])
    ),
    lambda session, stage_id: admin_service.publish_stage(session, stage_id),
    lambda session, stage_id: admin_service.unpublish_stage(session, stage_id),
], ids=["create", "update", "replace_items", "reorder", "publish", "unpublish"])
def test_editing_locks_stages_without_blocking_students(session, postgres_sql, change):
    stage, _ = _full_stage(session, status="draft")
    stage_id = stage.stage_id
    postgres_sql.clear()

    change(session, stage_id)

    assert postgres_sql[0].endswith("FROM roadmap_stage ORDER BY roadmap_stage.stage_id FOR NO KEY UPDATE")
    assert not any(sql.endswith("FOR UPDATE") for sql in postgres_sql)


def test_delete_locks_stage_for_update_before_checking_students(session, postgres_sql):
    stage = make_stage(session, 1, status="draft")
    session.commit()
    stage_id = stage.stage_id
    postgres_sql.clear()

    admin_service.delete_stage(session, stage_id)

    assert postgres_sql[0].endswith("FOR NO KEY UPDATE")
    exclusive = [index for index, sql in enumerate(postgres_sql) if sql.endswith("FOR UPDATE")]
    student_check = next(i for i, sql in enumerate(postgres_sql) if "FROM student_stage" in sql)
    assert len(exclusive) == 1
    assert exclusive[0] < student_check


def test_publish_locks_stage_then_problems_before_reading_items(session, postgres_sql):
    stage, _ = _full_stage(session, status="draft")
    stage_id = stage.stage_id
    postgres_sql.clear()

    admin_service.publish_stage(session, stage_id)

    problem_lock = next(i for i, sql in enumerate(postgres_sql) if sql.endswith("FOR SHARE"))
    read_items = next(
        i for i, sql in enumerate(postgres_sql) if "FROM roadmap_item JOIN problem" in sql
    )
    assert postgres_sql[0].endswith("FOR NO KEY UPDATE")
    assert postgres_sql[problem_lock].endswith("ORDER BY problem.problem_id FOR SHARE")
    assert 0 < problem_lock < read_items


@pytest.mark.parametrize("action", ["publish", "replace_items"])
def test_locked_problems_are_reloaded_from_database(session, action):
    """Bài đã nạp vào session rồi bị tắt ở nơi khác: phải xét theo giá trị mới trong DB."""
    stage, problems = _full_stage(session, status="draft" if action == "publish" else "published")
    stage_id, data = stage.stage_id, StageItemsRequest(**_payload(problems))
    problem = problems[0]
    assert problem.practice_enabled
    session.execute(
        update(Problem).where(Problem.problem_id == problem.problem_id).values(practice_enabled=False),
        execution_options={"synchronize_session": False},
    )
    assert problem.practice_enabled  # session vẫn giữ giá trị cũ

    with pytest.raises(ConflictError, match="đang tắt luyện tập"):
        if action == "publish":
            admin_service.publish_stage(session, stage_id)
        else:
            admin_service.replace_items(session, stage_id, data)

    assert not problem.practice_enabled


# ---------- Tình trạng lộ trình ----------


def test_health_of_empty_roadmap(api):
    assert api.get("/admin/roadmap/health").json() == {
        "stages": [], "low_problem_students": 0, "eligible_problems": 0,
    }


def test_health_lists_issues_of_every_stage(api, session):
    make_stage(session, 2, status="draft", reading_en="")
    _full_stage(session, 1)

    stages = api.get("/admin/roadmap/health").json()["stages"]

    assert [(stage["title_vi"], stage["title_en"]) for stage in stages] == [
        ("Chặng 1", "Stage 1"), ("Chặng 2", "Stage 2"),
    ]
    assert stages[0]["publish_issues"] == []
    assert [issue["code"] for issue in stages[1]["publish_issues"]] == [
        "MISSING_PRACTICE", "MISSING_APPLY", "MISSING_READING_EN",
    ]


def test_health_counts_students_with_fewer_than_seven_unsolved(api, session):
    first, second = make_stage(session, 1), make_stage(session, 2)
    eligible = [_bank(session, f"Bài {index}") for index in range(9)]
    course = make_course(session, make_user(session, "teacher", Role.TEACHER), "C1")
    # Ba bài không được tính: bài của lớp, bài tắt luyện tập, bài chưa có testcase
    ineligible = [
        make_problem(session, make_lesson(session, course), total_number_testcase=10),
        _bank(session, "Tắt", practice_enabled=False),
        _bank(session, "Trống", total_number_testcase=0),
        # Chỉ có con số total_number_testcase, không có dòng testcase nào
        make_problem(session, title="Đếm khống", total_number_testcase=10),
    ]
    enough = make_user(session, "enough", Role.STUDENT)  # còn đúng 7 bài
    low = make_user(session, "low", Role.STUDENT)  # còn 6 bài, mở hai chặng vẫn đếm một lần
    fresh = make_user(session, "fresh", Role.STUDENT)  # chưa giải bài nào
    outsider = make_user(session, "outsider", Role.STUDENT)  # chưa vào lộ trình
    for problem in [*eligible[:2], *ineligible]:
        make_solve(session, enough, problem)
    for problem in eligible[:3]:
        make_solve(session, low, problem)
    for problem in eligible:
        make_solve(session, outsider, problem)
    for student, stage in [(enough, first), (low, first), (low, second), (fresh, first)]:
        _open_stage(session, student, stage)

    body = api.get("/admin/roadmap/health").json()

    assert (body["eligible_problems"], body["low_problem_students"]) == (9, 1)


def test_health_counts_students_without_solves_when_bank_is_small(api, session):
    stage = make_stage(session, 1)
    for index in range(6):
        _bank(session, f"Bài {index}")
    for name in ("a", "b"):
        _open_stage(session, make_user(session, name, Role.STUDENT), stage)

    body = api.get("/admin/roadmap/health").json()

    assert (body["eligible_problems"], body["low_problem_students"]) == (6, 2)


def test_health_query_count_does_not_grow_with_students(session, engine):
    stage = make_stage(session, 1)
    _open_stage(session, make_user(session, "first", Role.STUDENT), stage)
    with count_queries(engine) as one_student:
        admin_service.get_health(session)
    for index in range(5):
        _open_stage(session, make_user(session, f"more{index}", Role.STUDENT), stage)

    with count_queries(engine) as six_students:
        assert admin_service.get_health(session).low_problem_students == 6

    assert six_students.count == one_student.count
