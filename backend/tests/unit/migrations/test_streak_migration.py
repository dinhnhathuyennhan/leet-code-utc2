"""Test migration e8f9a0b1c2d3 (bảng lửa, bài hôm nay và đặt lại ``counts_for_streak``).

Chạy migration trên SQLite trong bộ nhớ với các bảng tối thiểu ở trạng thái d7e8f9a0b1c2.
"""

import importlib.util
import io
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlmodel.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[3]
MIGRATION_PATH = (
    BACKEND_DIR / "alembic" / "versions" / "e8f9a0b1c2d3_add_streak_and_daily_problem.py"
)
S1, S2 = "1" * 32, "2" * 32
NEW_TABLES = {"streak_day", "daily_problem"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_e8f9a0b1c2d3", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load_migration()


@pytest.fixture()
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as conn:
        for sql in (
            'CREATE TABLE "user" (user_id CHAR(32) PRIMARY KEY)',
            "CREATE TABLE problem (problem_id INTEGER PRIMARY KEY, source_problem_id INTEGER)",
            "CREATE TABLE submission (submission_id INTEGER PRIMARY KEY, problem_id INTEGER, "
            "student_id CHAR(32), status VARCHAR, submitted_datetime DATETIME)",
            "CREATE TABLE problem_solve (student_id CHAR(32), problem_id INTEGER, "
            "first_solved_at DATETIME, counts_for_streak BOOLEAN NOT NULL, "
            "PRIMARY KEY (student_id, problem_id))",
        ):
            conn.execute(text(sql))
        # 1, 2, 3: bài ngân hàng; 10, 11: bản sao trên lớp của bài 1; 12: bài chỉ có trên lớp
        conn.execute(text(
            "INSERT INTO problem VALUES (1, NULL), (2, NULL), (3, NULL), (10, 1), (11, 1), "
            "(12, NULL)"
        ))
    yield engine
    engine.dispose()


def _run(engine, step):
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        step()


def _add_submission(engine, problem_id, student_id, day, status="accepted"):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO submission (problem_id, student_id, status, submitted_datetime) "
                "VALUES (:p, :s, :st, :d)"
            ),
            {"p": problem_id, "s": student_id, "st": status,
             "d": f"2026-01-{day:02d} 00:00:00.000000"},
        )


def _add_solve(engine, student_id, problem_id, day, counts=True):
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO problem_solve VALUES (:s, :p, :d, :c)"),
            {"s": student_id, "p": problem_id, "d": f"2026-01-{day:02d} 00:00:00.000000",
             "c": counts},
        )


def _solves(engine):
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(
            "SELECT student_id, problem_id, substr(first_solved_at, 1, 10), counts_for_streak "
            "FROM problem_solve ORDER BY 1, 2"
        ))]


def test_upgrade_backfills_missing_solves_and_resets_every_row(engine):
    _add_solve(engine, S1, 2, 20)
    _add_submission(engine, 2, S1, 3)  # đã có dòng: giữ nguyên mốc, không thêm dòng
    _add_submission(engine, 10, S1, 9)
    _add_submission(engine, 11, S1, 4)  # bản sao khác của cùng bài nguồn, sớm hơn
    _add_submission(engine, 12, S1, 7)
    _add_submission(engine, 3, S1, 1, status="wrong_answer")
    _add_submission(engine, 2, S2, 8)  # sinh viên khác chưa có dòng

    _run(engine, migration.upgrade)

    assert _solves(engine) == [
        (S1, 1, "2026-01-04", 0), (S1, 2, "2026-01-20", 0), (S1, 12, "2026-01-07", 0),
        (S2, 2, "2026-01-08", 0),
    ]


def test_upgrade_on_empty_data(engine):
    _run(engine, migration.upgrade)

    assert _solves(engine) == []


def test_upgrade_creates_tables_keys_and_indexes(engine):
    _run(engine, migration.upgrade)

    inspector = inspect(engine)
    assert {
        table: inspector.get_pk_constraint(table)["constrained_columns"] for table in NEW_TABLES
    } == {"streak_day": ["student_id", "day"], "daily_problem": ["student_id", "day"]}
    assert {
        (table, fk["constrained_columns"][0], fk["referred_table"], fk["options"].get("ondelete"))
        for table in NEW_TABLES
        for fk in inspector.get_foreign_keys(table)
    } == {
        ("streak_day", "student_id", "user", None),
        ("daily_problem", "student_id", "user", None),
        ("daily_problem", "problem_id", "problem", "CASCADE"),
    }
    assert [
        (index["name"], index["column_names"]) for index in inspector.get_indexes("daily_problem")
    ] == [("ix_daily_problem_problem_id", ["problem_id"])]


def test_downgrade_drops_tables_without_restoring_flags_then_upgrades_again(engine):
    _add_solve(engine, S1, 1, 2)
    _run(engine, migration.upgrade)

    _run(engine, migration.downgrade)

    assert not NEW_TABLES & set(inspect(engine).get_table_names())
    assert _solves(engine) == [(S1, 1, "2026-01-02", 0)]

    _run(engine, migration.upgrade)
    assert set(inspect(engine).get_table_names()) >= NEW_TABLES


def _offline_postgres_sql(step) -> str:
    buffer = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer}
    )
    with Operations.context(context):
        step()
    return buffer.getvalue()


def test_postgres_sql_renders():
    upgrade_sql = _offline_postgres_sql(migration.upgrade)
    downgrade_sql = _offline_postgres_sql(migration.downgrade)

    assert upgrade_sql.count("CREATE TABLE") == len(NEW_TABLES)
    assert upgrade_sql.count("student_id UUID NOT NULL") == len(NEW_TABLES)
    assert "late BOOLEAN DEFAULT false NOT NULL" in upgrade_sql
    assert "NOT (EXISTS" in upgrade_sql
    assert "UPDATE problem_solve SET counts_for_streak=false" in upgrade_sql
    assert downgrade_sql.count("DROP TABLE") == len(NEW_TABLES)
