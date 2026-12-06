"""Tests for migration c6d7e8f9a0b1 (drop legacy grading columns).

The migration runs against an in-memory SQLite database with minimal ``problem`` and
``testcase`` tables in the state b5c6d7e8f9a0 left them (nullable ``signature`` plus
the legacy columns).
"""

import importlib.util
import io
import json
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[3]
MIGRATION_PATH = (
    BACKEND_DIR / "alembic" / "versions" / "c6d7e8f9a0b1_drop_legacy_grading_columns.py"
)
SIGNATURE = json.dumps(
    {"function_name": "f", "params": [{"name": "a", "type": "int"}], "return_type": "int"}
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_c6d7e8f9a0b1", MIGRATION_PATH)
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
        conn.execute(text(
            "CREATE TABLE problem (problem_id INTEGER PRIMARY KEY, title VARCHAR(255) NOT NULL, "
            "signature JSON, start_format_code VARCHAR NOT NULL, starter_codes JSON NOT NULL)"
        ))
        conn.execute(text(
            "CREATE TABLE testcase (testcase_id INTEGER PRIMARY KEY, "
            "problem_id INTEGER NOT NULL REFERENCES problem (problem_id), "
            "input VARCHAR NOT NULL, expected_output VARCHAR NOT NULL, "
            "input_type VARCHAR NOT NULL, expected_output_type VARCHAR NOT NULL, "
            "is_sample BOOLEAN NOT NULL)"
        ))
    yield engine
    engine.dispose()


def _run(engine, step):
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        step()


def _add_problem(engine, problem_id, signature):
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO problem VALUES (:id, 't', :sig, 'def f(): pass', '{}')"),
            {"id": problem_id, "sig": signature},
        )
        conn.execute(
            text(
                "INSERT INTO testcase VALUES (:id, :id, '[1]', '1', 'json_args', 'json', 1)"
            ),
            {"id": problem_id},
        )


def _columns(engine, table):
    return {column["name"] for column in inspect(engine).get_columns(table)}


def test_upgrade_drops_legacy_columns_and_keeps_data(engine):
    _add_problem(engine, 1, SIGNATURE)

    _run(engine, migration.upgrade)

    assert _columns(engine, "problem") == {"problem_id", "title", "signature"}
    assert _columns(engine, "testcase") == {
        "testcase_id", "problem_id", "input", "expected_output", "is_sample",
    }
    with engine.connect() as conn:
        assert conn.execute(text("SELECT signature FROM problem")).scalar_one() == SIGNATURE
        assert conn.execute(text("SELECT input FROM testcase")).scalar_one() == "[1]"
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("INSERT INTO problem VALUES (2, 't', NULL)"))


@pytest.mark.parametrize("legacy_signature", [None, "null"])
def test_upgrade_refuses_while_legacy_problems_remain(engine, legacy_signature):
    _add_problem(engine, 1, SIGNATURE)
    _add_problem(engine, 2, legacy_signature)

    with pytest.raises(RuntimeError, match="Còn 1 đề chưa có chữ ký"):
        _run(engine, migration.upgrade)

    # Nothing changed: the guard runs before any ALTER.
    assert "start_format_code" in _columns(engine, "problem")
    assert "input_type" in _columns(engine, "testcase")


def test_upgrade_on_empty_tables(engine):
    _run(engine, migration.upgrade)

    assert "starter_codes" not in _columns(engine, "problem")


def test_downgrade_restores_columns_with_defaults(engine):
    _add_problem(engine, 1, SIGNATURE)
    _run(engine, migration.upgrade)

    _run(engine, migration.downgrade)

    assert {"start_format_code", "starter_codes"} <= _columns(engine, "problem")
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT input_type, expected_output_type FROM testcase")
        ).one()
        assert tuple(row) == ("json_args", "json")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO problem (problem_id, title) VALUES (2, 't')"))


def _offline_postgres_sql(step) -> str:
    buffer = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer}
    )
    with Operations.context(context):
        step()
    return buffer.getvalue()


def test_upgrade_on_postgres_alters_in_place(monkeypatch):
    # Offline mode cannot run the guard query, which is covered above.
    monkeypatch.setattr(migration, "count_problems_without_signature", lambda bind: 0)

    sql = _offline_postgres_sql(migration.upgrade)

    assert "ALTER TABLE problem ALTER COLUMN signature SET NOT NULL" in sql
    for table, column in [
        ("problem", "starter_codes"),
        ("problem", "start_format_code"),
        ("testcase", "input_type"),
        ("testcase", "expected_output_type"),
    ]:
        assert f"ALTER TABLE {table} DROP COLUMN {column}" in sql
    # batch_alter_table must not fall back to recreating tables on PostgreSQL.
    assert "CREATE TABLE" not in sql


def test_downgrade_on_postgres_alters_in_place():
    sql = _offline_postgres_sql(migration.downgrade)

    assert "ALTER TABLE problem ALTER COLUMN signature DROP NOT NULL" in sql
    assert "ALTER TABLE testcase ADD COLUMN input_type VARCHAR DEFAULT 'json_args' NOT NULL" in sql
    assert "CREATE TABLE" not in sql
