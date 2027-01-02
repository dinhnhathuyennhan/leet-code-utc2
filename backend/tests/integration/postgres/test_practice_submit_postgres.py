"""Nộp bài luyện tập trên PostgreSQL thật: request đồng thời và khoá dòng.

SQLite bỏ qua ``FOR UPDATE``/``FOR SHARE`` nên các tình huống đua chỉ kiểm tra được ở job
PostgreSQL của CI. Test dùng database riêng rồi xoá đi.
"""

import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine, create_engine, delete, text
from sqlmodel import Session, SQLModel, select

from app.core.database import engine as shared_engine
from app.core.dependencies import Role
from app.core.exceptions import ConflictError
from app.models import Problem, Submission, Testcase, User
from app.modules.practice import progress, submission_service
from app.modules.submissions.judge0 import grading_queue
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.support.fixtures.builders import (
    make_problem,
    make_stage,
    make_stage_item,
    make_submission,
    make_testcase,
    make_user,
)

JOIN_TIMEOUT = 15
CODE = CodeRequest(language="python", code="def two_sum(nums, target):\n    return [0, 1]\n")


@pytest.fixture()
def database() -> Iterator[Engine]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"practice_submit_{uuid.uuid4().hex[:10]}"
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


@pytest.fixture()
def queued(monkeypatch) -> list[int]:
    ids: list[int] = []
    monkeypatch.setattr(
        grading_queue, "enqueue", lambda submission_id, *a, **k: ids.append(submission_id)
    )
    return ids


@dataclass
class Scenario:
    student_id: uuid.UUID
    problem_ids: list[int]


@pytest.fixture()
def scenario(database: Engine) -> Scenario:
    """Một sinh viên và hai bài ở chặng 1, đã ``sync_progress`` nên request không phải ghi tiến độ."""
    with Session(database) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        stage = make_stage(session, 1)
        problem_ids = []
        for index in range(2):
            problem = make_problem(session, title=f"P{index}", total_number_testcase=1)
            make_testcase(session, problem, is_sample=True)
            make_stage_item(session, stage, problem, "practice", index)
            problem_ids.append(problem.problem_id)
        session.commit()
        progress.sync_progress(session, student.user_id)
        return Scenario(student.user_id, problem_ids)


def _failed_submission(database: Engine, scenario: Scenario) -> int:
    with Session(database) as session:
        submission = make_submission(
            session, session.get(Problem, scenario.problem_ids[0]),
            session.get(User, scenario.student_id), status="internal_error",
        )
        session.commit()
        return submission.submission_id


def _start(database: Engine, *actions: Callable[[Session], object]):
    """Chạy các việc cùng lúc, mỗi việc một session; trả về (threads, kết quả hoặc lỗi)."""
    barrier = threading.Barrier(len(actions))
    results: list[object] = []

    def work(action: Callable[[Session], object]) -> None:
        try:
            with Session(database) as session:
                barrier.wait(JOIN_TIMEOUT)
                results.append(action(session))
        except Exception as exc:
            results.append(exc)

    threads = [threading.Thread(target=work, args=(action,)) for action in actions]
    for thread in threads:
        thread.start()
    return threads, results


def _join(threads: list[threading.Thread]) -> None:
    for thread in threads:
        thread.join(JOIN_TIMEOUT)
        assert not thread.is_alive()


def _wait_until_blocked(database: Engine, count: int = 1) -> None:
    """Chờ tới khi có ít nhất ``count`` kết nối cùng đang đợi khoá."""
    deadline = time.monotonic() + JOIN_TIMEOUT
    with database.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        while time.monotonic() < deadline:
            if conn.execute(text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )).scalar_one() >= count:
                return
            time.sleep(0.02)
    pytest.fail(f"Không đủ {count} request chờ khoá")


def _submit(scenario: Scenario, problem_id: int) -> Callable[[Session], object]:
    return lambda session: submission_service.submit(
        session, problem_id, CODE, session.get(User, scenario.student_id)
    ).submission_id


def _regrade(scenario: Scenario, submission_id: int) -> Callable[[Session], object]:
    return lambda session: submission_service.regrade(
        session, submission_id, session.get(User, scenario.student_id)
    ).submission_id


@pytest.mark.parametrize("same_problem", [True, False])
def test_only_one_of_two_concurrent_submits_succeeds(database, scenario, queued, same_problem):
    """Giữ khoá ``user`` tới khi cả hai request cùng chờ, để chúng chắc chắn đua nhau.

    Dùng ``FOR UPDATE`` để chặn cả khoá ngoại lúc thêm bài nộp: nếu ``submit`` không tự khoá
    ``user``, cả hai request kiểm tra xong mới dừng ở câu INSERT, rồi cùng thành công.
    """
    first, second = scenario.problem_ids
    with Session(database) as blocker:
        blocker.get(User, scenario.student_id, with_for_update=True)
        threads, results = _start(
            database, _submit(scenario, first), _submit(scenario, first if same_problem else second)
        )
        _wait_until_blocked(database, 2)
        blocker.rollback()
    _join(threads)

    accepted = [result for result in results if isinstance(result, int)]
    assert len(accepted) == 1, results
    assert sum(isinstance(result, ConflictError) for result in results) == 1, results
    assert queued == accepted
    with Session(database) as session:
        assert session.exec(select(Submission.submission_id)).all() == accepted


@pytest.mark.parametrize("action", ["submit", "regrade", "rejudge"])
def test_waits_for_admin_testcase_edit_then_sees_the_new_state(
    database, scenario, queued, action
):
    """Admin giữ khoá bài và xoá hết testcase: request vào sau phải chờ rồi nhận 409."""
    problem_id = scenario.problem_ids[0]
    submission_id = _failed_submission(database, scenario)
    run = {
        "submit": _submit(scenario, problem_id),
        "regrade": _regrade(scenario, submission_id),
        "rejudge": lambda session: submission_service.rejudge_failed(session, problem_id),
    }[action]

    with Session(database) as admin:
        problem = admin.get(Problem, problem_id, with_for_update=True)
        threads, results = _start(database, run)
        _wait_until_blocked(database)
        admin.exec(delete(Testcase).where(Testcase.problem_id == problem_id))
        problem.total_number_testcase = 0
        admin.commit()
    _join(threads)

    assert [type(result) for result in results] == [ConflictError], results
    assert queued == []
    with Session(database) as session:
        assert session.exec(select(Submission.status)).all() == ["internal_error"]


def test_concurrent_regrade_and_rejudge_queue_the_submission_once(database, scenario, queued):
    submission_id = _failed_submission(database, scenario)
    threads, results = _start(
        database,
        _regrade(scenario, submission_id),
        lambda session: submission_service.rejudge_failed(
            session, scenario.problem_ids[0]
        ).queued,
    )
    _join(threads)

    assert queued == [submission_id], results
    # Bên thua: regrade báo 409, hoặc rejudge không còn bài nào
    assert any(isinstance(result, ConflictError) or result == 0 for result in results), results
