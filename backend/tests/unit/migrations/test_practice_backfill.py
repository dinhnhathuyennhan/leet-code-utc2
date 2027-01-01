"""Test migration d7e8f9a0b1c2 (bảng lộ trình luyện tập và nạp dữ liệu cũ).

Chạy migration trên SQLite trong bộ nhớ với các bảng tối thiểu ở trạng thái a1e2b3c4d5f6.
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

from app.modules.problems.deduplication import problem_content_identity

BACKEND_DIR = Path(__file__).resolve().parents[3]
MIGRATION_PATH = (
    BACKEND_DIR / "alembic" / "versions" / "d7e8f9a0b1c2_add_practice_roadmap.py"
)
S1, S2 = "1" * 32, "2" * 32
NEW_TABLES = {"roadmap_stage", "roadmap_item", "problem_solve", "student_stage"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_d7e8f9a0b1c2", MIGRATION_PATH)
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
        conn.execute(text('CREATE TABLE "user" (user_id CHAR(32) PRIMARY KEY)'))
        conn.execute(text(
            "CREATE TABLE problem (problem_id INTEGER PRIMARY KEY, lesson_id INTEGER, "
            "exam_id INTEGER, "
            "title VARCHAR(255) NOT NULL, function_name VARCHAR(100), signature JSON NOT NULL, "
            "description VARCHAR NOT NULL, constraints VARCHAR NOT NULL)"
        ))
        conn.execute(text(
            "CREATE TABLE submission (submission_id INTEGER PRIMARY KEY, "
            "problem_id INTEGER NOT NULL REFERENCES problem (problem_id), "
            'student_id CHAR(32) NOT NULL REFERENCES "user" (user_id), '
            "status VARCHAR NOT NULL, manual_score FLOAT, submitted_datetime DATETIME NOT NULL)"
        ))
        conn.execute(text('INSERT INTO "user" VALUES (:a), (:b)'), {"a": S1, "b": S2})
    yield engine
    engine.dispose()


def _run(engine, step):
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        step()


def _row(problem_id, *, title="Two Sum", function_name="two_sum", signature=None, **overrides):
    return {
        "problem_id": problem_id, "title": title, "description": "Return indexes.",
        "constraints": "1 <= n", "function_name": function_name,
        "signature": signature or {"function_name": "two_sum"}, **overrides,
    }


def _add_problem(engine, problem_id, lesson_id=None, exam_id=None, **overrides):
    row = _row(problem_id, **overrides)
    row["signature"] = json.dumps(row["signature"])
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO problem (problem_id, lesson_id, exam_id, title, function_name, signature, "
                "description, constraints) VALUES (:problem_id, :lesson_id, :exam_id, :title, "
                ":function_name, :signature, :description, :constraints)"
            ),
            {**row, "lesson_id": lesson_id, "exam_id": exam_id},
        )


def _add_submission(engine, problem_id, student_id, day, status="accepted", manual_score=None):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO submission (problem_id, student_id, status, manual_score, "
                "submitted_datetime) VALUES (:p, :s, :st, :m, :d)"
            ),
            {"p": problem_id, "s": student_id, "st": status, "m": manual_score,
             "d": f"2026-01-{day:02d} 00:00:00.000000"},
        )


def _all(engine, sql):
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(sql))]


# ---------- match_copies ----------


def test_match_copies_links_unique_match_ignoring_case_and_spaces():
    bank = [_row(1), _row(2, title="Three Sum")]
    copies = [_row(10, title="  two   SUM "), _row(11, title="Three Sum")]

    assert migration.match_copies(bank, copies) == {10: 1, 11: 2}


def test_match_copies_skips_zero_or_many_matches():
    bank = [_row(1), _row(2), _row(3, title="Three Sum")]
    copies = [_row(10), _row(11, title="Unknown"), _row(12, title="Three Sum")]

    assert migration.match_copies(bank, copies) == {12: 3}


@pytest.mark.parametrize("field", ["title", "description", "constraints", "function_name"])
def test_match_copies_requires_every_content_field_to_match(field):
    assert migration.match_copies([_row(1)], [_row(10, **{field: "different"})]) == {}


def test_match_copies_falls_back_to_signature_function_name():
    assert migration.match_copies([_row(1)], [_row(10, function_name=None)]) == {10: 1}


def test_match_copies_on_empty_input():
    assert migration.match_copies([], [_row(10)]) == {}
    assert migration.match_copies([_row(1)], []) == {}


@pytest.mark.parametrize("overrides", [
    {}, {"title": "  \uff34\uff37\uff2f  Sum "}, {"function_name": None}, {"description": None},
])
def test_identity_copy_matches_application_logic(overrides):
    row = _row(1, **overrides)

    assert migration.content_identity(row) == problem_content_identity(row)


# ---------- upgrade và backfill ----------


def test_upgrade_links_copies_and_backfills_solves(engine):
    _add_problem(engine, 1)
    _add_problem(engine, 10, lesson_id=5)
    _add_problem(engine, 11, lesson_id=6)
    _add_problem(engine, 12, lesson_id=6, title="Lesson only")
    _add_submission(engine, 10, S1, 9)
    _add_submission(engine, 11, S1, 4)  # bản sao khác của cùng bài nguồn, sớm hơn
    _add_submission(engine, 10, S1, 2, status="wrong_answer")
    _add_submission(engine, 12, S1, 7)
    _add_submission(engine, 10, S2, 8)
    _add_submission(engine, 12, S2, 3, status="wrong_answer", manual_score=10)

    _run(engine, migration.upgrade)

    assert _all(engine, "SELECT problem_id, source_problem_id FROM problem ORDER BY 1") == [
        (1, None), (10, 1), (11, 1), (12, None),
    ]
    rows = _all(
        engine,
        "SELECT student_id, problem_id, substr(first_solved_at, 1, 10), counts_for_streak "
        "FROM problem_solve ORDER BY 1, 2",
    )
    assert rows == [
        (S1, 1, "2026-01-04", 0), (S1, 12, "2026-01-07", 0), (S2, 1, "2026-01-08", 0),
    ]


def test_upgrade_sets_defaults_for_existing_rows(engine):
    _add_problem(engine, 1)
    _add_submission(engine, 1, S1, 1, status="wrong_answer")

    _run(engine, migration.upgrade)

    assert _all(engine, "SELECT practice_enabled, testcases_updated_at FROM problem") == [(1, None)]
    assert _all(engine, "SELECT total_testcases, queued_at FROM submission") == [(None, None)]
    assert _all(engine, "SELECT * FROM problem_solve") == []


def test_upgrade_creates_foreign_keys_and_indexes(engine):
    _run(engine, migration.upgrade)

    inspector = inspect(engine)
    actions = {
        (table, fk["constrained_columns"][0]): fk["options"].get("ondelete")
        for table in NEW_TABLES | {"problem"}
        for fk in inspector.get_foreign_keys(table)
    }
    assert actions == {
        ("problem", "source_problem_id"): "SET NULL",
        ("roadmap_item", "stage_id"): "CASCADE",
        ("roadmap_item", "problem_id"): "RESTRICT",
        ("problem_solve", "problem_id"): "CASCADE",
        ("problem_solve", "student_id"): None,
        ("student_stage", "stage_id"): "CASCADE",
        ("student_stage", "student_id"): None,
    }
    indexes = {
        (table, index["name"], tuple(index["column_names"]), bool(index["unique"]))
        for table in NEW_TABLES | {"problem"}
        for index in inspector.get_indexes(table)
    }
    assert indexes == {
        ("problem", "ix_problem_source_problem_id", ("source_problem_id",), False),
        ("roadmap_item", "ix_roadmap_item_stage_id", ("stage_id",), False),
        ("problem_solve", "ix_problem_solve_problem_id", ("problem_id",), False),
        ("student_stage", "ix_student_stage_stage_id", ("stage_id",), False),
    }


def test_upgrade_creates_primary_keys_and_unique_constraints(engine):
    _run(engine, migration.upgrade)

    inspector = inspect(engine)
    assert {
        table: inspector.get_pk_constraint(table)["constrained_columns"] for table in NEW_TABLES
    } == {
        "roadmap_stage": ["stage_id"],
        "roadmap_item": ["item_id"],
        "problem_solve": ["student_id", "problem_id"],
        "student_stage": ["student_id", "stage_id"],
    }
    assert {
        (table, unique["name"], tuple(unique["column_names"]))
        for table in NEW_TABLES
        for unique in inspector.get_unique_constraints(table)
    } == {("roadmap_item", "uq_roadmap_item_problem", ("problem_id",))}


def test_migrated_database_rejects_a_problem_in_two_stages(engine):
    _add_problem(engine, 1)
    _run(engine, migration.upgrade)
    insert = text(
        "INSERT INTO roadmap_item (stage_id, problem_id, section, position) "
        "VALUES (:stage, 1, 'practice', 1)"
    )
    with engine.begin() as conn:
        conn.execute(insert, {"stage": 1})

    with pytest.raises(IntegrityError, match=r"roadmap_item\.problem_id"), engine.begin() as conn:
        conn.execute(insert, {"stage": 2})


def test_downgrade_then_upgrade_again(engine):
    _add_problem(engine, 1)
    _add_problem(engine, 10, lesson_id=5)
    _add_submission(engine, 10, S1, 9)
    _run(engine, migration.upgrade)

    _run(engine, migration.downgrade)

    inspector = inspect(engine)
    assert not NEW_TABLES & set(inspector.get_table_names())
    assert {c["name"] for c in inspector.get_columns("problem")} == {
        "problem_id", "lesson_id", "exam_id", "title", "function_name", "signature", "description",
        "constraints",
    }
    assert not {"total_testcases", "queued_at"} & {
        c["name"] for c in inspector.get_columns("submission")
    }
    assert len(_all(engine, "SELECT * FROM submission")) == 1

    _run(engine, migration.upgrade)
    assert _all(engine, "SELECT problem_id FROM problem_solve") == [(1,)]


def _offline_postgres_sql(step) -> str:
    buffer = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer}
    )
    with Operations.context(context):
        step()
    return buffer.getvalue()


def test_postgres_alters_existing_tables_in_place(monkeypatch):
    # Chế độ offline không đọc được dữ liệu; hai bước này đã có test riêng ở trên.
    monkeypatch.setattr(migration, "link_copies", lambda connection: None)
    monkeypatch.setattr(migration, "backfill_solves", lambda connection: None)

    upgrade_sql = _offline_postgres_sql(migration.upgrade)
    downgrade_sql = _offline_postgres_sql(migration.downgrade)

    assert "ALTER TABLE problem ADD COLUMN practice_enabled BOOLEAN DEFAULT true NOT NULL" in upgrade_sql
    assert "ON DELETE SET NULL" in upgrade_sql
    assert upgrade_sql.count("CREATE TABLE") == len(NEW_TABLES)
    assert "CREATE TABLE" not in downgrade_sql
    assert "ALTER TABLE problem DROP COLUMN source_problem_id" in downgrade_sql


# ---------- bài kiểm tra ----------


def test_exam_problem_is_linked_as_copy_and_never_used_as_source(engine):
    _add_problem(engine, 1)
    _add_problem(engine, 10, exam_id=5)
    _add_problem(engine, 11, exam_id=5, title="Only In Exam")
    _add_problem(engine, 12, lesson_id=7, title="Only In Exam")

    _run(engine, migration.upgrade)

    assert _all(engine, "SELECT problem_id, source_problem_id FROM problem ORDER BY problem_id") == [
        (1, None), (10, 1), (11, None), (12, None),
    ]


def test_accepted_exam_submission_is_backfilled_for_the_bank_problem(engine):
    _add_problem(engine, 1)
    _add_problem(engine, 10, exam_id=5)
    _add_submission(engine, 10, S1, 9)

    _run(engine, migration.upgrade)

    assert _all(engine, "SELECT problem_id, counts_for_streak FROM problem_solve") == [(1, 0)]
