"""Ghi tiến độ luyện tập trên PostgreSQL thật: hai worker đồng thời và chờ khoá.

SQLite bỏ qua ``FOR UPDATE`` và không có ``lock_timeout`` nên hai việc này chỉ kiểm tra được
ở job PostgreSQL của CI. Việc mở chặng phụ thuộc mọi chặng đang công bố trong database, nên
test dùng database riêng rồi xoá đi.
"""

import logging
import os
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlmodel import Session, SQLModel, select

from app.core.database import engine as shared_engine
from app.core.dependencies import Role
from app.models import Problem, ProblemSolve, StudentStage, Submission
from app.modules.practice import progress
from tests.support.fixtures.builders import (
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_submission,
    make_user,
)

JOIN_TIMEOUT = 15


@pytest.fixture()
def database() -> Iterator[Engine]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"practice_progress_{uuid.uuid4().hex[:10]}"
    admin = shared_engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(shared_engine.url.set(database=name))
    try:
        SQLModel.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@dataclass
class Scenario:
    student_id: uuid.UUID
    stage_id: int
    # Hai bài nộp đang chấm, là bài đúng thứ 4 và thứ 5 của chặng 3 + 3
    fourth: int
    fifth: int


@pytest.fixture()
def stage_problems(database: Engine) -> tuple[int, list[int]]:
    """Chặng 3 luyện tay + 3 vận dụng; trả về id chặng và id các bài theo thứ tự đó."""
    with Session(database) as session:
        stage = make_stage(session, 1)
        problem_ids = []
        for section in ("practice", "apply"):
            for index in range(3):
                problem = make_problem(session, title=f"{section}-{index}")
                make_stage_item(session, stage, problem, section, index)
                problem_ids.append(problem.problem_id)
        session.commit()
        return stage.stage_id, problem_ids


def _scenario(database: Engine, stage_problems: tuple[int, list[int]]) -> Scenario:
    stage_id, problem_ids = stage_problems
    with Session(database) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        problems = [session.get(Problem, problem_id) for problem_id in problem_ids]
        for index in (0, 1, 3):  # 2 luyện tay, 1 vận dụng
            make_submission(session, problems[index], student, status="accepted")
            make_solve(session, student, problems[index])
        fourth = make_submission(session, problems[2], student, status="processing")
        fifth = make_submission(session, problems[4], student, status="processing")
        session.commit()
        return Scenario(student.user_id, stage_id, fourth.submission_id, fifth.submission_id)


def _accept(database: Engine, submission_id: int) -> None:
    """Như máy chấm: lưu kết quả ``accepted`` ở transaction riêng, trước khi ghi tiến độ."""
    with Session(database) as session:
        session.get(Submission, submission_id).status = "accepted"
        session.commit()


def _state(database: Engine, student_id: uuid.UUID) -> tuple[int, list[str | None]]:
    """(số bài đã giải, ``passed_via`` của từng dòng chặng)."""
    with Session(database) as session:
        solves = session.exec(select(ProblemSolve).where(ProblemSolve.student_id == student_id)).all()
        stages = session.exec(select(StudentStage).where(StudentStage.student_id == student_id)).all()
        return len(solves), [row.passed_via for row in stages]


def _wait_until_blocked(database: Engine) -> None:
    deadline = time.monotonic() + JOIN_TIMEOUT
    with database.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        while time.monotonic() < deadline:
            if conn.execute(text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )).scalar_one():
                return
            time.sleep(0.02)
    pytest.fail("Worker thứ hai không chờ khoá")


def test_two_workers_recording_fourth_and_fifth_solve(database: Engine, stage_problems, caplog):
    for _ in range(10):
        scenario = _scenario(database, stage_problems)
        barrier = threading.Barrier(2)

        def work(submission_id: int, barrier: threading.Barrier = barrier) -> None:
            barrier.wait(JOIN_TIMEOUT)
            _accept(database, submission_id)
            progress.record_accepted(submission_id, database)

        threads = [
            threading.Thread(target=work, args=(submission_id,))
            for submission_id in (scenario.fourth, scenario.fifth)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(JOIN_TIMEOUT)
            assert not thread.is_alive()

        # Qua chặng ngay, không phải chờ sync_progress bù
        assert _state(database, scenario.student_id) == (5, ["completed"])
        with Session(database) as session:
            progress.sync_progress(session, scenario.student_id)
        assert _state(database, scenario.student_id) == (5, ["completed"])
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]


def test_second_worker_waits_and_sees_first_workers_solve(database: Engine, stage_problems):
    """Ép đúng thứ tự gây mất việc qua chặng: worker 1 đã ghi nhưng chưa commit khi worker 2 vào."""
    scenario = _scenario(database, stage_problems)
    _accept(database, scenario.fourth)
    with Session(database) as first:
        progress._sync(first, scenario.student_id)
        _accept(database, scenario.fifth)
        second = threading.Thread(target=progress.record_accepted, args=(scenario.fifth, database))
        second.start()
        _wait_until_blocked(database)
        first.commit()
    second.join(JOIN_TIMEOUT)

    assert not second.is_alive()
    assert _state(database, scenario.student_id) == (5, ["completed"])


def test_concurrent_first_page_opens_do_not_collide(database: Engine, stage_problems):
    scenario = _scenario(database, stage_problems)
    barrier = threading.Barrier(4)
    errors: list[Exception] = []

    def open_page() -> None:
        try:
            with Session(database) as session:
                barrier.wait(JOIN_TIMEOUT)
                progress.sync_progress(session, scenario.student_id)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=open_page) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(JOIN_TIMEOUT)
        assert not thread.is_alive()

    assert errors == []
    assert _state(database, scenario.student_id) == (3, [None])


def test_record_accepted_gives_up_when_student_stage_is_locked(
    database: Engine, stage_problems, caplog
):
    scenario = _scenario(database, stage_problems)
    _accept(database, scenario.fourth)
    with Session(database) as session:
        progress.sync_progress(session, scenario.student_id)
    assert _state(database, scenario.student_id) == (4, [None])
    _accept(database, scenario.fifth)

    with Session(database) as blocker:
        blocker.exec(
            select(StudentStage)
            .where(StudentStage.student_id == scenario.student_id)
            .with_for_update()
        ).one()
        started = time.monotonic()
        with caplog.at_level(logging.ERROR):
            progress.record_accepted(scenario.fifth, database)
        elapsed = time.monotonic() - started

    assert 1.5 <= elapsed < 5
    assert "LockNotAvailable" in caplog.text
    # Rollback sạch, lần mở trang sau bù đủ
    assert _state(database, scenario.student_id) == (4, [None])
    with Session(database) as session:
        progress.sync_progress(session, scenario.student_id)
        # lock_timeout chỉ có hiệu lực trong transaction của record_accepted
        assert session.connection().execute(text("SHOW lock_timeout")).scalar_one() == "0"
    assert _state(database, scenario.student_id) == (5, ["completed"])
