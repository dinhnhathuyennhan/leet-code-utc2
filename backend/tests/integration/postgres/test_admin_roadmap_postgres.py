"""Khoá dòng khi Admin sửa lộ trình, sinh viên mở chặng và bài bị tắt cùng lúc, trên PostgreSQL thật.

Chỉ chạy ở job PostgreSQL của CI. Test tạo database riêng rồi xoá đi, vì service khoá và đánh
số lại mọi chặng trong database. Mọi kết nối đều có ``lock_timeout`` và ``statement_timeout``, nên
luồng phụ bị kẹt thì PostgreSQL tự huỷ câu lệnh thay vì treo cả job.
"""

import os
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlmodel import Session, SQLModel, select

from app.core.database import db_connect_args
from app.core.database import engine as shared_engine
from app.core.dependencies import Role
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import now_utc
from app.models import Problem, RoadmapItem, RoadmapStage, StudentStage
from app.modules.practice import admin_service, progress
from app.modules.practice.schemas import (
    StageCreateRequest,
    StageItemInput,
    StageItemsRequest,
    StageReorderRequest,
    StageUpdateRequest,
)
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import ProblemUpdateRequest
from tests.support.fixtures.builders import make_problem, make_stage, make_stage_item, make_user

WAIT_SECONDS = 10
DATABASE_TIMEOUTS = "-c lock_timeout=15s -c statement_timeout=20s"
FULL_SECTIONS = ["practice"] * 3 + ["apply"] * 3


@pytest.fixture()
def database() -> Iterator[Engine]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"admin_roadmap_{uuid.uuid4().hex[:10]}"
    admin = shared_engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(
        shared_engine.url.set(database=name),
        connect_args={**db_connect_args(), "options": DATABASE_TIMEOUTS},
    )
    try:
        SQLModel.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture()
def seeded(database: Engine) -> tuple[uuid.UUID, list[int]]:
    """Một sinh viên và hai chặng nháp."""
    with Session(database) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        stages = [make_stage(session, position, status="draft") for position in (1, 2)]
        result = student.user_id, [stage.stage_id for stage in stages]
        session.commit()
    return result


def _insert_student_stage(session: Session, student_id: uuid.UUID, stage_id: int) -> None:
    """Chèn nhưng chưa commit; chờ khoá quá 3 giây thì PostgreSQL báo lỗi."""
    session.execute(text("SET LOCAL lock_timeout = '3s'"))
    session.add(StudentStage(student_id=student_id, stage_id=stage_id, unlocked_at=now_utc()))
    session.flush()


def _wait_until_blocked(engine: Engine, count: int = 1) -> None:
    """Chờ tới khi có ít nhất ``count`` kết nối của database này đang đợi khoá."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        with engine.connect() as conn:
            waiting = conn.execute(text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )).scalar_one()
        if waiting >= count:
            return
        time.sleep(0.05)
    pytest.fail(f"Không đủ {count} kết nối phải đợi khoá")


@pytest.mark.parametrize("change", ["update", "reorder"])
def test_open_edit_does_not_block_student_opening_stage(database, seeded, monkeypatch, change):
    student_id, stage_ids = seeded
    with Session(database) as admin, Session(database) as student:
        with monkeypatch.context() as patch:
            # Giữ transaction của Admin mở: thay đổi đã gửi xuống DB nhưng chưa commit
            patch.setattr(admin, "commit", admin.flush)
            if change == "update":
                admin_service.update_stage(admin, stage_ids[0], StageUpdateRequest(title_vi="Mới"))
            else:
                admin_service.reorder_stages(admin, StageReorderRequest(order=stage_ids[::-1]))

        for stage_id in stage_ids:
            _insert_student_stage(student, student_id, stage_id)
        student.commit()
        admin.commit()

    with Session(database) as session:
        assert set(session.exec(select(StudentStage.stage_id)).all()) == set(stage_ids)
        first = session.get(RoadmapStage, stage_ids[0])
        assert (first.title_vi, first.position) == (("Mới", 1) if change == "update" else ("Chặng 1", 2))


def test_delete_waits_for_student_opening_the_stage(database, seeded):
    """Sinh viên mở chặng đúng lúc Admin xoá: lệnh xoá phải chờ rồi bị từ chối."""
    student_id, (stage_id, _) = seeded

    def delete() -> None:
        with Session(database) as admin:
            admin_service.delete_stage(admin, stage_id)

    with ThreadPoolExecutor(max_workers=1) as executor, Session(database) as student:
        _insert_student_stage(student, student_id, stage_id)
        deleting = executor.submit(delete)
        try:
            _wait_until_blocked(database)
            student.commit()
        finally:
            student.rollback()  # luôn nhả khoá, kẻo luồng xoá treo mãi

        with pytest.raises(ConflictError):
            deleting.result(timeout=WAIT_SECONDS)

    with Session(database) as session:
        assert session.get(RoadmapStage, stage_id) is not None
        assert session.exec(select(StudentStage.stage_id)).all() == [stage_id]


def test_publish_waits_for_problem_being_disabled(database, seeded):
    """Bài bị tắt nhưng chưa commit: công bố phải chờ rồi bị từ chối."""
    _, (stage_id, _) = seeded
    with Session(database) as session:
        stage = session.get(RoadmapStage, stage_id)
        for position, section in enumerate(FULL_SECTIONS, start=1):
            problem = make_problem(session, title=f"Bài {position}", total_number_testcase=10)
            make_stage_item(session, stage, problem, section, position)
        problem_id = problem.problem_id
        session.commit()

    def publish() -> None:
        with Session(database) as admin:
            admin_service.publish_stage(admin, stage_id)

    with ThreadPoolExecutor(max_workers=1) as executor, Session(database) as editor:
        editor.get(Problem, problem_id).practice_enabled = False
        editor.flush()
        publishing = executor.submit(publish)
        try:
            _wait_until_blocked(database)
            editor.commit()
        finally:
            editor.rollback()  # luôn nhả khoá, kẻo luồng công bố treo mãi

        with pytest.raises(ConflictError, match="đang tắt luyện tập"):
            publishing.result(timeout=WAIT_SECONDS)

    with Session(database) as session:
        assert session.get(RoadmapStage, stage_id).status == "draft"


# ─── Hai Admin sửa lộ trình cùng lúc ──────────────────────────────────────────


def _run_together(database: Engine, *actions: Callable[[Session], object]) -> list:
    """Giữ khoá một chặng tới khi mọi việc cùng phải chờ, rồi thả ra để chúng chắc chắn đua nhau."""

    def work(action: Callable[[Session], object]) -> object:
        with Session(database) as session:
            return action(session)

    with ThreadPoolExecutor(max_workers=len(actions)) as executor, Session(database) as blocker:
        blocker.exec(select(RoadmapStage.stage_id).with_for_update()).all()
        running = [executor.submit(work, action) for action in actions]
        try:
            _wait_until_blocked(database, len(actions))
        finally:
            blocker.rollback()
        return [task.result(timeout=WAIT_SECONDS) for task in running]


def _stage_order(database: Engine) -> list[tuple[int, int]]:
    with Session(database) as session:
        return [tuple(row) for row in session.exec(
            select(RoadmapStage.position, RoadmapStage.stage_id)
            .order_by(RoadmapStage.position, RoadmapStage.stage_id)
        )]


def test_concurrent_creates_get_different_positions(database, seeded):
    _, stage_ids = seeded

    created = _run_together(database, *(
        lambda session, title=title: admin_service.create_stage(
            session, StageCreateRequest(title_vi=title, title_en=title)
        )
        for title in ("A", "B")
    ))

    assert sorted(stage.position for stage in created) == [3, 4]
    assert _stage_order(database) == [
        (1, stage_ids[0]), (2, stage_ids[1]),
        *sorted((stage.position, stage.stage_id) for stage in created),
    ]


def test_concurrent_reorders_leave_one_complete_order(database, seeded):
    """Mỗi lệnh chỉ đổi chỗ hai chặng: nếu tính trên thứ tự cũ thì hai kết quả trộn vào nhau."""
    _, (first, second) = seeded
    with Session(database) as session:
        third = make_stage(session, 3, status="draft").stage_id
        session.commit()
    orders = [[second, first, third], [first, third, second]]

    _run_together(database, *(
        lambda session, order=order: admin_service.reorder_stages(
            session, StageReorderRequest(order=order)
        )
        for order in orders
    ))

    assert _stage_order(database) in [list(enumerate(order, start=1)) for order in orders]


# ─── Đổi thứ tự đúng lúc sinh viên mở lộ trình ────────────────────────────────


@pytest.mark.parametrize("first", ["admin", "student"])
def test_reorder_while_student_opens_first_stage(database, seeded, monkeypatch, first):
    """Hai bên không chặn nhau, và chặng đã mở vẫn mở sau khi đổi thứ tự."""
    student_id, stage_ids = seeded
    with Session(database) as session:
        for stage in session.exec(select(RoadmapStage)).all():
            stage.status = "published"
        session.commit()

    def reorder(session: Session) -> None:
        admin_service.reorder_stages(session, StageReorderRequest(order=stage_ids[::-1]))

    def open_roadmap(session: Session) -> None:
        progress.sync_progress(session, student_id)

    earlier, later = (reorder, open_roadmap) if first == "admin" else (open_roadmap, reorder)
    with Session(database) as holder, Session(database) as other:
        with monkeypatch.context() as patch:
            # Đã ghi xuống DB nhưng chưa commit, nên vẫn giữ mọi khoá
            patch.setattr(holder, "commit", holder.flush)
            earlier(holder)
        other.execute(text("SET LOCAL lock_timeout = '3s'"))
        later(other)
        holder.commit()

    # Cả hai chưa thấy thay đổi của nhau, nên chặng được mở là chặng đầu của thứ tự cũ
    with Session(database) as session:
        assert progress.unlocked_stage_ids(session, student_id) == {stage_ids[0]}
        open_roadmap(session)
        assert progress.unlocked_stage_ids(session, student_id) == set(stage_ids)
    assert _stage_order(database) == [(1, stage_ids[1]), (2, stage_ids[0])]


# ─── Thêm bài vào chặng công bố đúng lúc bài bị tắt luyện tập ─────────────────


@pytest.mark.parametrize("first", ["disable", "add"])
def test_add_to_published_stage_races_with_disabling_the_problem(
    database, seeded, monkeypatch, first
):
    """Bên vào sau phải chờ rồi nhận 409; chặng công bố không bao giờ chứa bài đã tắt."""
    _, (stage_id, _) = seeded
    with Session(database) as session:
        stage = session.get(RoadmapStage, stage_id)
        problem_ids = []
        for position, section in enumerate([*FULL_SECTIONS, "challenge"], start=1):
            problem = make_problem(session, title=f"Bài {position}", total_number_testcase=10)
            problem_ids.append(problem.problem_id)
            if section != "challenge":
                make_stage_item(session, stage, problem, section, position)
        stage.status = "published"
        session.commit()
    *in_stage, added = problem_ids

    def add(session: Session) -> None:
        admin_service.replace_items(session, stage_id, StageItemsRequest(items=[
            StageItemInput(problem_id=problem_id, section=section)
            for problem_id, section in zip(problem_ids, [*FULL_SECTIONS, "challenge"], strict=True)
        ]))

    def disable(session: Session) -> None:
        problem_service.update_bank_problem(
            session, added, ProblemUpdateRequest(practice_enabled=False)
        )

    earlier, later = (disable, add) if first == "disable" else (add, disable)

    def run_later() -> None:
        with Session(database) as session:
            later(session)

    with ThreadPoolExecutor(max_workers=1) as executor, Session(database) as holder:
        with monkeypatch.context() as patch:
            patch.setattr(holder, "commit", holder.flush)
            earlier(holder)
        waiting = executor.submit(run_later)
        try:
            _wait_until_blocked(database)
            holder.commit()
        finally:
            holder.rollback()  # luôn nhả khoá, kẻo luồng phụ chờ tới hết lock_timeout

        with pytest.raises(ConflictError, match="tắt luyện tập"):
            waiting.result(timeout=WAIT_SECONDS)

    with Session(database) as session:
        assert session.get(Problem, added).practice_enabled is (first == "add")
        items = set(session.exec(
            select(RoadmapItem.problem_id).where(RoadmapItem.stage_id == stage_id)
        ).all())
    assert items == (set(problem_ids) if first == "add" else set(in_stage))
