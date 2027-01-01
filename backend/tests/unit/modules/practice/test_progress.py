"""Luật "đã giải", mở chặng và qua chặng (app/modules/practice/progress.py)."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, create_engine, select

from app.core.dependencies import Role
from app.models import Problem, ProblemSolve, RoadmapItem, RoadmapStage, StudentStage, User
from app.modules.practice import progress
from tests.support.fixtures.builders import (
    make_course,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_submission,
    make_user,
)
from tests.support.fixtures.user_fixtures import vn
from tests.support.query_counter import count_queries

SUBMITTED_AT = vn(2026, 1, 10)


@pytest.fixture()
def student(session: Session) -> User:
    return make_user(session, "6451000001", Role.STUDENT)


def _stage(
    session: Session, position: int, *, practice: int = 3, apply: int = 3, challenge: int = 0,
    status: str = "published",
) -> tuple[RoadmapStage, dict[str, list[Problem]]]:
    """Chặng có đủ bài ngân hàng; trả về chặng và các bài theo từng phần."""
    stage = make_stage(session, position, status=status)
    problems: dict[str, list[Problem]] = {}
    for section, count in (("practice", practice), ("apply", apply), ("challenge", challenge)):
        problems[section] = [
            make_problem(session, title=f"{position}-{section}-{index}") for index in range(count)
        ]
        for index, problem in enumerate(problems[section]):
            make_stage_item(session, stage, problem, section, index)
    return stage, problems


def _solve(session: Session, student: User, problems: list[Problem]) -> None:
    for problem in problems:
        make_solve(session, student, problem)


def _rows(session: Session, student: User) -> dict[int, StudentStage]:
    session.expire_all()
    rows = session.exec(select(StudentStage).where(StudentStage.student_id == student.user_id))
    return {row.stage_id: row for row in rows}


def _solves(session: Session) -> dict[int, ProblemSolve]:
    session.expire_all()
    return {row.problem_id: row for row in session.exec(select(ProblemSolve))}


def _writes(statements: list[str]) -> list[str]:
    return [sql for sql in statements if not sql.lstrip().upper().startswith("SELECT")]


# ---------- Qua chặng ----------
@pytest.mark.parametrize("practice,apply,via", [
    (3, 1, None), (3, 2, "completed"), (2, 3, "completed"), (0, 3, "skipped"), (0, 2, None), (1, 2, None),
])
def test_pass_rule_with_three_plus_three(session, student, practice, apply, via):
    stage, problems = _stage(session, 1)
    _solve(session, student, problems["practice"][:practice] + problems["apply"][:apply])

    progress.recompute_stages(session, student.user_id)

    row = _rows(session, student)[stage.stage_id]
    assert row.passed_via == via
    assert (row.passed_at is not None) == (via is not None)


def test_both_conditions_met_is_recorded_as_completed(session, student):
    stage, problems = _stage(session, 1)
    _solve(session, student, problems["practice"] + problems["apply"])

    progress.recompute_stages(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_via == "completed"


@pytest.mark.parametrize("solved_practice,via", [(5, None), (6, "completed")])
def test_required_threshold_rounds_up(session, student, solved_practice, via):
    # 6 + 3 = 9 bài bắt buộc: 80% là 7,2 nên cần 8
    stage, problems = _stage(session, 1, practice=6)
    _solve(session, student, problems["practice"][:solved_practice] + problems["apply"][:2])

    progress.recompute_stages(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_via == via


def test_twelve_practice_and_no_apply_does_not_pass(session, student):
    stage, problems = _stage(session, 1, practice=12)
    _solve(session, student, problems["practice"])

    progress.recompute_stages(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_at is None


def test_challenge_problems_do_not_count(session, student):
    stage, problems = _stage(session, 1, challenge=3)
    _solve(session, student, problems["challenge"] + problems["practice"][:2] + problems["apply"][:2])

    progress.recompute_stages(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_at is None


def test_other_student_solves_do_not_count(session, student):
    stage, problems = _stage(session, 1)
    other = make_user(session, "6451000002", Role.STUDENT)
    _solve(session, other, problems["practice"] + problems["apply"])

    progress.recompute_stages(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_at is None
    assert _rows(session, other) == {}


# ---------- Mở chặng ----------
def test_no_stage_at_all(session, student):
    progress.sync_progress(session, student.user_id)

    assert _rows(session, student) == {}
    assert progress.unlocked_stage_ids(session, student.user_id) == set()
    assert progress.solved_problem_ids(session, student.user_id) == set()


def test_published_stage_without_items_is_not_passed(session, student):
    first = make_stage(session, 1)
    make_stage(session, 2)

    progress.recompute_stages(session, student.user_id)

    rows = _rows(session, student)
    assert set(rows) == {first.stage_id}
    assert rows[first.stage_id].passed_at is None


def test_first_published_stage_is_unlocked_without_any_solve(session, student):
    _stage(session, 1, status="draft")
    first, _ = _stage(session, 2)
    _stage(session, 3)

    progress.sync_progress(session, student.user_id)

    assert progress.unlocked_stage_ids(session, student.user_id) == {first.stage_id}


def test_repeated_sync_without_solves_keeps_only_first_stage_open(session, student):
    first, _ = _stage(session, 1)
    _stage(session, 2)
    _stage(session, 3)

    for _ in range(3):
        progress.sync_progress(session, student.user_id)

        rows = _rows(session, student)
        assert set(rows) == {first.stage_id}
        assert rows[first.stage_id].passed_at is None


def test_passing_a_stage_keeps_its_unlocked_at(session, student, monkeypatch):
    stage, problems = _stage(session, 1)
    opened_at, passed_at = SUBMITTED_AT, SUBMITTED_AT + timedelta(days=3)
    monkeypatch.setattr(progress, "now_utc", lambda: opened_at)
    progress.sync_progress(session, student.user_id)

    _solve(session, student, problems["apply"])
    monkeypatch.setattr(progress, "now_utc", lambda: passed_at)
    progress.sync_progress(session, student.user_id)

    row = _rows(session, student)[stage.stage_id]
    assert (row.unlocked_at, row.passed_at) == (opened_at, passed_at)


def test_position_decides_order_not_stage_id(session, student):
    _stage(session, 2)
    first, _ = _stage(session, 1)

    progress.recompute_stages(session, student.user_id)

    assert progress.unlocked_stage_ids(session, student.user_id) == {first.stage_id}


def test_stage_solved_before_unlock_passes_and_cascades(session, student):
    stage1, problems1 = _stage(session, 1)
    stage2, problems2 = _stage(session, 2)
    stage3, _ = _stage(session, 3)
    stage4, _ = _stage(session, 4)
    _solve(session, student, problems2["apply"])
    progress.recompute_stages(session, student.user_id)
    assert set(_rows(session, student)) == {stage1.stage_id}

    _solve(session, student, problems1["practice"] + problems1["apply"])
    progress.recompute_stages(session, student.user_id)

    rows = _rows(session, student)
    assert {stage_id: row.passed_via for stage_id, row in rows.items()} == {
        stage1.stage_id: "completed", stage2.stage_id: "skipped", stage3.stage_id: None,
    }
    assert stage4.stage_id not in rows


def test_newly_published_stage_unlocks_for_finished_student(session, student):
    _, problems = _stage(session, 1)
    draft, _ = _stage(session, 2, status="draft")
    _solve(session, student, problems["apply"])
    progress.sync_progress(session, student.user_id)
    assert draft.stage_id not in _rows(session, student)

    draft.status = "published"
    session.commit()
    progress.sync_progress(session, student.user_id)

    assert draft.stage_id in progress.unlocked_stage_ids(session, student.user_id)


def test_inserted_stage_does_not_relock_later_stage(session, student):
    stage1, problems1 = _stage(session, 1)
    stage3, problems3 = _stage(session, 3)
    _solve(session, student, problems1["apply"])
    progress.recompute_stages(session, student.user_id)
    before = _rows(session, student)[stage1.stage_id].passed_at

    stage2, _ = _stage(session, 2)
    _solve(session, student, problems3["apply"])
    progress.recompute_stages(session, student.user_id)

    rows = _rows(session, student)
    assert set(rows) == {stage1.stage_id, stage2.stage_id, stage3.stage_id}
    assert rows[stage1.stage_id].passed_at == before
    assert rows[stage2.stage_id].passed_at is None
    assert rows[stage3.stage_id].passed_via == "skipped"


def test_adding_items_does_not_revoke_a_passed_stage(session, student):
    stage1, problems = _stage(session, 1)
    stage2, _ = _stage(session, 2)
    _solve(session, student, problems["practice"] + problems["apply"][:2])
    progress.recompute_stages(session, student.user_id)
    passed_at = _rows(session, student)[stage1.stage_id].passed_at

    for index in range(5):
        make_stage_item(session, stage1, make_problem(session, title=f"new-{index}"), "practice", 10 + index)
    progress.recompute_stages(session, student.user_id)

    rows = _rows(session, student)
    assert (rows[stage1.stage_id].passed_at, rows[stage1.stage_id].passed_via) == (passed_at, "completed")
    assert stage2.stage_id in rows


def test_unpublished_stage_is_skipped_when_finding_previous(session, student):
    stage1, problems = _stage(session, 1)
    stage2, _ = _stage(session, 2)
    stage3, _ = _stage(session, 3)
    _solve(session, student, problems["apply"])
    progress.recompute_stages(session, student.user_id)
    assert progress.unlocked_stage_ids(session, student.user_id) == {stage1.stage_id, stage2.stage_id}

    stage2.status = "draft"
    session.commit()
    progress.recompute_stages(session, student.user_id)

    # Chặng bị gỡ không còn được trả về, nhưng dòng của nó vẫn giữ
    assert progress.unlocked_stage_ids(session, student.user_id) == {stage1.stage_id, stage3.stage_id}
    assert stage2.stage_id in _rows(session, student)


def test_removing_required_item_lets_student_pass(session, student):
    stage, problems = _stage(session, 1, practice=4)
    _solve(session, student, problems["practice"][:3] + problems["apply"][:2])
    progress.sync_progress(session, student.user_id)
    assert _rows(session, student)[stage.stage_id].passed_at is None

    removed = problems["practice"][3].problem_id
    session.delete(session.exec(select(RoadmapItem).where(RoadmapItem.problem_id == removed)).one())
    session.commit()
    progress.sync_progress(session, student.user_id)

    assert _rows(session, student)[stage.stage_id].passed_via == "completed"


# ---------- Bài đã giải ----------
@pytest.fixture()
def lesson(session: Session):
    teacher = make_user(session, "GV001", Role.TEACHER)
    return make_lesson(session, make_course(session, teacher, "C1"))


def test_solving_class_copy_counts_for_bank_problem(session, student, lesson):
    stage, problems = _stage(session, 1)
    for bank in problems["apply"]:
        copy = make_problem(session, lesson, title=bank.title, source_problem_id=bank.problem_id)
        make_submission(session, copy, student, status="accepted")

    progress.sync_progress(session, student.user_id)

    assert progress.solved_problem_ids(session, student.user_id) == {
        bank.problem_id for bank in problems["apply"]
    }
    assert _rows(session, student)[stage.stage_id].passed_via == "skipped"


def test_class_problem_without_source_is_recorded_as_itself(session, student, lesson):
    problem = make_problem(session, lesson)
    make_submission(session, problem, student, status="accepted")

    progress.sync_progress(session, student.user_id)

    assert progress.solved_problem_ids(session, student.user_id) == {problem.problem_id}


def test_earlier_accept_moves_first_solved_at_back(session, student, lesson):
    bank = make_problem(session)
    copy = make_problem(session, lesson, source_problem_id=bank.problem_id)
    make_submission(session, bank, student, status="accepted", submitted_datetime=SUBMITTED_AT)
    progress.sync_progress(session, student.user_id)
    row = _solves(session)[bank.problem_id]
    assert (row.first_solved_at, row.counts_for_streak) == (SUBMITTED_AT, True)
    row.counts_for_streak = False
    earlier = SUBMITTED_AT - timedelta(days=2)
    make_submission(session, copy, student, status="accepted", submitted_datetime=earlier)
    make_submission(
        session, bank, student, status="accepted", submitted_datetime=SUBMITTED_AT + timedelta(days=2)
    )

    progress.sync_progress(session, student.user_id)

    solves = _solves(session)
    assert set(solves) == {bank.problem_id}
    assert solves[bank.problem_id].first_solved_at == earlier
    # Cờ của dòng cũ giữ nguyên: bài nạp từ dữ liệu cũ không tự được tính lửa
    assert solves[bank.problem_id].counts_for_streak is False


def test_sync_restores_missing_solve(session, student):
    stage, problems = _stage(session, 1)
    for problem in problems["apply"]:
        make_submission(session, problem, student, status="wrong_answer",
                        submitted_datetime=SUBMITTED_AT - timedelta(days=1))
        make_submission(session, problem, student, status="accepted", submitted_datetime=SUBMITTED_AT)

    progress.sync_progress(session, student.user_id)

    assert {row.first_solved_at for row in _solves(session).values()} == {SUBMITTED_AT}
    assert _rows(session, student)[stage.stage_id].passed_via == "skipped"


@pytest.fixture()
def fail_save(monkeypatch):
    """``fail_save(error, times)``: lần ghi bài đã giải nào cũng ghi thật, rồi ``times`` lần đầu ném lỗi."""
    save = progress._save_solves

    def install(error: Exception, times: int) -> list[int]:
        calls: list[int] = []

        def save_then_fail(session, student_id, solves):
            save(session, student_id, solves)
            calls.append(len(solves))
            if len(calls) <= times:
                raise error

        monkeypatch.setattr(progress, "_save_solves", save_then_fail)
        return calls

    return install


def test_sync_retries_once_after_integrity_error(session, student, fail_save):
    """Bài gốc bị xoá giữa lúc đọc và lúc ghi: bỏ phần ghi dở, đọc lại từ đầu rồi ghi đủ."""
    problem = make_problem(session)
    make_submission(session, problem, student, status="accepted")
    session.commit()
    calls = fail_save(IntegrityError("INSERT", {}, Exception("foreign key")), times=1)

    progress.sync_progress(session, student.user_id)

    assert calls == [1, 1]  # lần hai vẫn thấy thiếu, tức là lần một đã rollback
    session.rollback()  # chỉ còn những gì đã commit
    assert progress.solved_problem_ids(session, student.user_id) == {problem.problem_id}


@pytest.mark.parametrize(
    ("error", "attempts"),
    [(IntegrityError("INSERT", {}, Exception("foreign key")), 2), (RuntimeError("boom"), 1)],
    ids=["integrity-error-twice", "other-error"],
)
def test_sync_raises_when_retry_does_not_apply(session, student, fail_save, error, attempts):
    make_submission(session, make_problem(session), student, status="accepted")
    session.commit()
    calls = fail_save(error, times=2)

    with pytest.raises(type(error)):
        progress.sync_progress(session, student.user_id)

    assert len(calls) == attempts
    session.rollback()
    assert progress.solved_problem_ids(session, student.user_id) == set()


def test_sync_ignores_other_students_and_failed_submissions(session, student):
    problem = make_problem(session)
    other = make_user(session, "6451000002", Role.STUDENT)
    make_submission(session, problem, other, status="accepted")
    make_submission(session, problem, student, status="internal_error", manual_score=10)

    progress.sync_progress(session, student.user_id)

    assert _solves(session) == {}


def test_sync_twice_writes_nothing_new(session, engine, student):
    _, problems = _stage(session, 1)
    _stage(session, 2)
    for problem in problems["apply"]:
        make_submission(session, problem, student, status="accepted")
    progress.sync_progress(session, student.user_id)
    student_id = student.user_id
    before = [row.model_dump() for row in (*_solves(session).values(), *_rows(session, student).values())]

    with count_queries(engine) as queries:
        progress.sync_progress(session, student_id)

    assert _writes(queries.statements) == []
    after = [row.model_dump() for row in (*_solves(session).values(), *_rows(session, student).values())]
    assert after == before


def test_sync_query_count_does_not_grow(session, engine):
    def measure(student_id) -> tuple[int, int]:
        counts = []
        for _ in range(2):  # lần đầu có ghi, lần sau không
            with count_queries(engine) as queries:
                progress.sync_progress(session, student_id)
            counts.append(queries.count)
        return counts[0], counts[1]

    def student_solving(code: str, problems: list[Problem]):
        student = make_user(session, code, Role.STUDENT)
        for problem in problems:
            make_submission(session, problem, student, status="accepted")
        session.commit()
        return student.user_id

    _, first = _stage(session, 1)
    small = measure(student_solving("6451000011", first["apply"]))
    everything = list(first["apply"])
    for position in range(2, 7):
        everything += _stage(session, position)[1]["apply"]
    large = measure(student_solving("6451000012", everything))

    assert large == small
    assert small[1] <= 6  # 1 bài đã giải, 3 ngày có lửa, 2 chặng


def test_core_functions_do_not_commit(session, student):
    _, problems = _stage(session, 1)
    make_submission(session, problems["apply"][0], student, status="accepted")
    session.commit()

    progress._sync(session, student.user_id)
    session.rollback()

    assert _solves(session) == {}
    assert _rows(session, student) == {}


# ---------- record_accepted ----------
def test_record_accepted_records_solve_and_passes_stage(session, engine, student):
    stage, problems = _stage(session, 1)
    next_stage, _ = _stage(session, 2)
    _solve(session, student, problems["apply"][:2])
    submission = make_submission(
        session, problems["apply"][2], student, status="accepted", submitted_datetime=SUBMITTED_AT
    )
    session.commit()
    submission_id = submission.submission_id
    commits = []
    event.listen(engine, "commit", commits.append)

    progress.record_accepted(submission_id, engine)

    # SET LOCAL lock_timeout hết tác dụng sau commit nên chỉ được commit một lần
    assert len(commits) == 1
    assert _solves(session)[problems["apply"][2].problem_id].first_solved_at == SUBMITTED_AT
    rows = _rows(session, student)
    assert rows[stage.stage_id].passed_via == "skipped"
    assert next_stage.stage_id in rows


def test_record_accepted_twice_is_harmless(session, engine, student):
    submission = make_submission(session, make_problem(session), student, status="accepted")
    session.commit()
    submission_id = submission.submission_id

    progress.record_accepted(submission_id, engine)
    progress.record_accepted(submission_id, engine)

    assert len(_solves(session)) == 1


def test_record_accepted_swallows_errors(session, engine, student, monkeypatch, caplog):
    stage, problems = _stage(session, 1)
    submission = make_submission(session, problems["apply"][0], student, status="accepted")
    session.commit()
    submission_id = submission.submission_id

    def fail(*_args):
        raise RuntimeError("boom")

    with monkeypatch.context() as patch, caplog.at_level(logging.ERROR):
        patch.setattr(progress, "_recompute", fail)
        progress.record_accepted(submission_id, engine)

    assert "boom" in caplog.text
    assert str(submission_id) in caplog.text
    # Lỗi sau khi đã ghi problem_solve: phải rollback cả hai, rồi được bù ở lần mở sau
    assert _solves(session) == {}
    progress.sync_progress(session, student.user_id)
    assert set(_solves(session)) == {problems["apply"][0].problem_id}
    assert stage.stage_id in _rows(session, student)


def test_record_accepted_swallows_database_errors(caplog):
    broken = create_engine("sqlite://")  # chưa có bảng nào
    try:
        with caplog.at_level(logging.ERROR):
            progress.record_accepted(1, broken)
    finally:
        broken.dispose()
    assert "OperationalError" in caplog.text


def test_record_accepted_ignores_non_accepted(session, engine, student):
    _stage(session, 1)
    submission = make_submission(session, make_problem(session), student, status="wrong_answer")
    session.commit()
    submission_id = submission.submission_id

    progress.record_accepted(submission_id, engine)
    progress.record_accepted(submission_id + 1, engine)  # bài nộp đã bị xoá

    assert _solves(session) == {}
    assert _rows(session, student) == {}
