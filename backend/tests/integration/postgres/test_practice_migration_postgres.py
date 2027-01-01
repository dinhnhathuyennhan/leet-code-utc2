"""Migration khu luyện tập trên PostgreSQL thật: upgrade, downgrade, upgrade lại có dữ liệu.

Chỉ chạy ở job PostgreSQL của CI. Test tạo database riêng rồi xoá đi, nên không đụng tới
database dùng chung với các test khác. Alembic chạy ở tiến trình con vì ``alembic/env.py`` đọc
kết nối từ biến môi trường và cấu hình lại logging.
"""

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, inspect, text

from app.core.database import engine as shared_engine

BACKEND_DIR = Path(__file__).resolve().parents[3]
BEFORE, REVISION, STREAK_REVISION = "a1e2b3c4d5f6", "d7e8f9a0b1c2", "e8f9a0b1c2d3"
NEW_TABLES = {"roadmap_stage", "roadmap_item", "problem_solve", "student_stage"}
STREAK_TABLES = {"streak_day", "daily_problem"}


@pytest.fixture()
def database() -> Iterator[Engine]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    name = f"practice_migration_{uuid.uuid4().hex[:10]}"
    admin = shared_engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(shared_engine.url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


def _alembic(engine: Engine, *args: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR, env={**os.environ, "DB_NAME": engine.url.database},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def _seed(engine: Engine) -> tuple[uuid.UUID, int, int]:
    """Một bài ngân hàng, một bản sao trong lớp và ba bài nộp của một sinh viên."""
    teacher, student = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        for user_id, code, role_id in ((teacher, None, 2), (student, "6451000001", 3)):
            conn.execute(
                text(
                    'INSERT INTO "user" (user_id, student_code, full_name, email, '
                    "hashed_password, must_change_password, role_id, token_version) "
                    "VALUES (:id, :code, 'User', :email, 'x', false, :role, 0)"
                ),
                {"id": user_id, "code": code, "email": f"{user_id}@example.com", "role": role_id},
            )
        conn.execute(
            text(
                "INSERT INTO course (course_id, course_name, created_by, term, start_date, "
                "end_date, total_number_student) VALUES ('C1', 'Course', :teacher, 'HK1', "
                "'2026-01-01T00:00:00Z', '2027-01-01T00:00:00Z', 1)"
            ),
            {"teacher": teacher},
        )
        lesson_id = conn.execute(text(
            "INSERT INTO lesson (lesson_number, lesson_name, course_id, total_number_assignment, "
            "total_number_student_finished, start_date, end_date) VALUES (1, 'Lesson', 'C1', 1, "
            "0, '2026-01-01', '2026-01-31') RETURNING lesson_id"
        )).scalar_one()
        bank_id, copy_id = (
            conn.execute(
                text(
                    "INSERT INTO problem (lesson_id, title, function_name, signature, "
                    "description, time_limit_seconds, constraints, level, start_datetime, "
                    "end_datetime, total_number_testcase) VALUES (:lesson_id, 'Two Sum', "
                    "'two_sum', CAST(:signature AS JSON), 'Find.', 2, 'n > 0', 'easy', "
                    "'2026-01-01T00:00:00Z', '2027-01-01T00:00:00Z', 0) RETURNING problem_id"
                ),
                {"lesson_id": lesson, "signature": '{"function_name": "two_sum"}'},
            ).scalar_one()
            for lesson in (None, lesson_id)
        )
        for day, status in ((9, "accepted"), (4, "accepted"), (2, "wrong_answer")):
            conn.execute(
                text(
                    "INSERT INTO submission (problem_id, student_id, language, submitted_code, "
                    "status, passed_count, submitted_datetime) VALUES (:problem, :student, "
                    "'python', 'x', :status, 0, CAST(:at AS TIMESTAMPTZ))"
                ),
                {"problem": copy_id, "student": student, "status": status,
                 "at": f"2026-01-{day:02d}T00:00:00Z"},
            )
    return student, bank_id, copy_id


def _assert_backfilled(engine: Engine, student: uuid.UUID, bank_id: int, copy_id: int) -> None:
    with engine.connect() as conn:
        source = conn.execute(
            text("SELECT source_problem_id FROM problem WHERE problem_id = :id"), {"id": copy_id}
        ).scalar_one()
        solves = conn.execute(text(
            "SELECT student_id, problem_id, "
            "to_char(first_solved_at AT TIME ZONE 'UTC', 'YYYY-MM-DD'), counts_for_streak "
            "FROM problem_solve"
        )).all()
    assert source == bank_id
    assert [tuple(row) for row in solves] == [(student, bank_id, "2026-01-04", False)]


def test_upgrade_downgrade_upgrade_with_existing_data(database: Engine):
    _alembic(database, "upgrade", BEFORE)
    student, bank_id, copy_id = _seed(database)

    _alembic(database, "upgrade", REVISION)
    _assert_backfilled(database, student, bank_id, copy_id)

    _alembic(database, "downgrade", BEFORE)
    inspector = inspect(database)
    assert not NEW_TABLES & set(inspector.get_table_names())
    assert "source_problem_id" not in {c["name"] for c in inspector.get_columns("problem")}
    with database.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM submission")).scalar_one() == 3

    _alembic(database, "upgrade", REVISION)
    _assert_backfilled(database, student, bank_id, copy_id)


def _seed_unrecorded_solve(engine: Engine, student: uuid.UUID, copy_id: int) -> tuple[int, int]:
    """Hai bài ngân hàng mới của giai đoạn 1: một bài giải rồi mà chưa ghi, một bài đã ghi.

    Bài chưa ghi được giải hai lần; bài đã ghi có mốc riêng và cờ ``true`` như khi ứng dụng ghi.
    """
    with engine.begin() as conn:
        unrecorded, recorded = (
            conn.execute(
                text(
                    "INSERT INTO problem (title, function_name, signature, description, "
                    "time_limit_seconds, constraints, level, start_datetime, end_datetime, "
                    "total_number_testcase) SELECT :title, function_name, signature, "
                    "description, time_limit_seconds, constraints, level, start_datetime, "
                    "end_datetime, 0 FROM problem WHERE problem_id = :copy RETURNING problem_id"
                ),
                {"title": title, "copy": copy_id},
            ).scalar_one()
            for title in ("Unrecorded", "Recorded")
        )
        for problem_id, day, status in (
            (unrecorded, 20, "accepted"), (unrecorded, 18, "accepted"),
            (unrecorded, 15, "wrong_answer"), (recorded, 12, "accepted"),
        ):
            conn.execute(
                text(
                    "INSERT INTO submission (problem_id, student_id, language, submitted_code, "
                    "status, passed_count, submitted_datetime) VALUES (:problem, :student, "
                    "'python', 'x', :status, 0, CAST(:at AS TIMESTAMPTZ))"
                ),
                {"problem": problem_id, "student": student, "status": status,
                 "at": f"2026-01-{day:02d}T00:00:00Z"},
            )
        conn.execute(
            text(
                "INSERT INTO problem_solve (student_id, problem_id, first_solved_at, "
                "counts_for_streak) VALUES (:student, :problem, '2026-01-12T00:00:00Z', true)"
            ),
            {"student": student, "problem": recorded},
        )
    return unrecorded, recorded


def _solves(engine: Engine) -> dict[int, tuple[str, bool]]:
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT problem_id, to_char(first_solved_at AT TIME ZONE 'UTC', 'YYYY-MM-DD'), "
            "counts_for_streak FROM problem_solve"
        )).all()
    return {problem_id: (day, counts) for problem_id, day, counts in rows}


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def test_streak_upgrade_downgrade_upgrade_with_existing_data(database: Engine):
    _alembic(database, "upgrade", BEFORE)
    student, bank_id, copy_id = _seed(database)
    _alembic(database, "upgrade", REVISION)
    unrecorded, recorded = _seed_unrecorded_solve(database, student, copy_id)
    assert _solves(database) == {bank_id: ("2026-01-04", False), recorded: ("2026-01-12", True)}
    # Bài chưa ghi lấy lần đúng sớm nhất; không bài cũ nào được tính lửa
    expected = {
        bank_id: ("2026-01-04", False),
        unrecorded: ("2026-01-18", False),
        recorded: ("2026-01-12", False),
    }

    _alembic(database, "upgrade", STREAK_REVISION)
    assert _solves(database) == expected
    assert _tables(database) >= STREAK_TABLES
    with database.begin() as conn:
        for table in STREAK_TABLES:
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        conn.execute(
            text("INSERT INTO streak_day (student_id, day, kind) "
                 "VALUES (:student, '2026-03-15', 'solved')"),
            {"student": student},
        )
        conn.execute(
            text("INSERT INTO daily_problem (student_id, day, problem_id, source) "
                 "VALUES (:student, '2026-03-15', :recorded, 'bank'), "
                 "(:student, '2026-03-16', :bank, 'review')"),
            {"student": student, "recorded": recorded, "bank": bank_id},
        )
    # late mặc định false; xoá bài thì chỉ dòng giao bài đó mất theo
    with database.connect() as conn, conn.begin() as transaction:
        assert conn.execute(text("SELECT late FROM streak_day")).scalar_one() is False
        for table in ("submission", "problem_solve", "problem"):
            conn.execute(
                text(f"DELETE FROM {table} WHERE problem_id = :id"), {"id": recorded})
        assert conn.execute(text("SELECT problem_id FROM daily_problem")).scalars().all() == [bank_id]
        assert conn.execute(text("SELECT count(*) FROM streak_day")).scalar_one() == 1
        transaction.rollback()

    _alembic(database, "downgrade", REVISION)
    assert not STREAK_TABLES & _tables(database)
    assert _tables(database) >= NEW_TABLES
    assert _solves(database) == expected  # tiến độ của giai đoạn 1 còn nguyên
    with database.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM submission")).scalar_one() == 7

    _alembic(database, "upgrade", STREAK_REVISION)
    assert _solves(database) == expected
    with database.connect() as conn:
        for table in STREAK_TABLES:
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
