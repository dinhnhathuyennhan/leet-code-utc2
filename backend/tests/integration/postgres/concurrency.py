"""Công cụ ép đúng thứ tự giữa các transaction trên PostgreSQL thật, không dựa vào sleep.

Một bên dừng lại giữa transaction (``pause_after``, hoặc một ``Session`` chưa commit), bên kia chạy
ở luồng khác; ``wait_until_blocked`` xác nhận bên kia đang chờ khoá thật rồi test mới cho đi tiếp.
"""

import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import Engine, create_engine, event, text
from sqlmodel import Session, SQLModel

from app.core.database import engine as shared_engine

TIMEOUT = 15


@contextmanager
def private_database(prefix: str) -> Iterator[Engine]:
    """Database riêng đã có đủ bảng, xoá đi khi xong; bỏ qua test nếu không có PostgreSQL."""
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"{prefix}_{uuid.uuid4().hex[:10]}"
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


class Task:
    """Một việc chạy ở luồng riêng; ``result`` trả kết quả hoặc ném lại lỗi của việc đó."""

    def __init__(self, action: Callable[[], object]):
        self._value: object = None
        self._error: Exception | None = None
        self._thread = threading.Thread(target=self._run, args=(action,), daemon=True)
        self._thread.start()

    def _run(self, action: Callable[[], object]) -> None:
        try:
            self._value = action()
        except Exception as exc:
            self._error = exc

    def result(self):
        self._thread.join(TIMEOUT)
        assert not self._thread.is_alive(), "việc chạy nền không kết thúc"
        if self._error is not None:
            raise self._error
        return self._value


def start(engine: Engine, action: Callable[[Session], object]) -> Task:
    """Chạy ``action`` ở luồng khác với session riêng."""

    def run() -> object:
        with Session(engine) as session:
            return action(session)

    return Task(run)


def wait_until_blocked(engine: Engine, count: int = 1) -> list[str]:
    """Chờ tới khi có ít nhất ``count`` kết nối đang đợi khoá; trả về các câu SQL đang bị chặn."""
    deadline = time.monotonic() + TIMEOUT
    queries: list[str] = []
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        while time.monotonic() < deadline:
            queries = list(conn.execute(text(
                "SELECT query FROM pg_stat_activity "
                "WHERE datname = current_database() AND cardinality(pg_blocking_pids(pid)) > 0"
            )).scalars())
            if len(queries) >= count:
                return queries
            time.sleep(0.02)
    pytest.fail(f"Cần {count} kết nối chờ khoá, chỉ có {len(queries)}: {queries}")


class Pause:
    """Điểm dừng của ``pause_after``."""

    def __init__(self) -> None:
        self._claimed = threading.Lock()
        self._reached = threading.Event()
        self._resumed = threading.Event()

    def hit(self) -> None:
        if self._claimed.acquire(blocking=False):  # chỉ dừng ở lần đầu
            self._reached.set()
            assert self._resumed.wait(TIMEOUT), "test không cho đi tiếp"

    def wait_reached(self) -> None:
        assert self._reached.wait(TIMEOUT), "không có transaction nào chạy tới điểm dừng"

    def resume(self) -> None:
        self._resumed.set()


@contextmanager
def pause_after(engine: Engine, sql_prefix: str) -> Iterator[Pause]:
    """Dừng transaction đầu tiên chạy xong câu SQL bắt đầu bằng ``sql_prefix``, trước khi commit.

    Mọi khoá của transaction đó được giữ nguyên tới khi gọi ``resume``.
    """
    pause = Pause()

    def stop(conn, cursor, statement, parameters, context, executemany) -> None:
        if statement.startswith(sql_prefix):
            pause.hit()

    event.listen(engine, "after_cursor_execute", stop)
    try:
        yield pause
    finally:
        pause.resume()
        event.remove(engine, "after_cursor_execute", stop)
