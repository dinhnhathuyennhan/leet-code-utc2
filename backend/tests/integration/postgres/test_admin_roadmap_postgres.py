"""Khoá dòng giữa Admin sửa lộ trình và sinh viên mở chặng, trên PostgreSQL thật.

Chỉ chạy ở job PostgreSQL của CI. Test tạo database riêng rồi xoá đi, vì service khoá và đánh
số lại mọi chặng trong database.
"""

import os
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlmodel import Session, SQLModel, select

from app.core.database import engine as shared_engine
from app.core.dependencies import Role
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import now_utc
from app.models import RoadmapStage, StudentStage
from app.modules.practice import admin_service
from app.modules.practice.schemas import StageReorderRequest, StageUpdateRequest
from tests.support.fixtures.builders import make_stage, make_user

WAIT_SECONDS = 10


@pytest.fixture()
def database() -> Iterator[Engine]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"admin_roadmap_{uuid.uuid4().hex[:10]}"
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


def _wait_until_blocked(engine: Engine) -> None:
    """Chờ tới khi có một kết nối của database này đang đợi khoá."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        with engine.connect() as conn:
            waiting = conn.execute(text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )).scalar_one()
        if waiting:
            return
        time.sleep(0.05)
    pytest.fail("Không có kết nối nào phải đợi khoá")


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
