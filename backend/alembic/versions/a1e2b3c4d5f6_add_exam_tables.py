"""add exam tables

Bài kiểm tra có giờ (docs/api-design-exam.md):

- bảng ``exam``, ``exam_attempt``, ``exam_draft``, ``exam_allowance``;
- ``problem.exam_id`` (bài thuộc bài kiểm tra; bài ngân hàng có cả lesson_id và exam_id NULL);
- ``submission.exam_attempt_id`` (bài nộp của một lượt thi);
- ``course.exam_weight_percent`` (trọng số điểm kiểm tra, mặc định 0 nên điểm cũ không đổi).

Chỉ thêm bảng/cột mới, không đụng dữ liệu cũ.

Revision ID: a1e2b3c4d5f6
Revises: c6d7e8f9a0b1
Create Date: 2026-12-25 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1e2b3c4d5f6"
down_revision: str | Sequence[str] | None = "c6d7e8f9a0b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "exam",
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("open_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("close_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["course.course_id"]),
        sa.PrimaryKeyConstraint("exam_id"),
    )
    op.create_index(op.f("ix_exam_course_id"), "exam", ["course_id"], unique=False)

    op.create_table(
        "exam_attempt",
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("end_reason", sa.String(length=30), nullable=True),
        sa.ForeignKeyConstraint(["exam_id"], ["exam.exam_id"]),
        sa.ForeignKeyConstraint(["student_id"], ["user.user_id"]),
        sa.PrimaryKeyConstraint("attempt_id"),
        sa.UniqueConstraint("exam_id", "student_id", "attempt_no", name="uq_exam_attempt_no"),
    )
    op.create_index(op.f("ix_exam_attempt_exam_id"), "exam_attempt", ["exam_id"], unique=False)
    op.create_index(
        op.f("ix_exam_attempt_student_id"), "exam_attempt", ["student_id"], unique=False
    )

    op.create_table(
        "exam_allowance",
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("extra_attempts", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exam.exam_id"]),
        sa.ForeignKeyConstraint(["student_id"], ["user.user_id"]),
        sa.PrimaryKeyConstraint("exam_id", "student_id"),
    )

    with op.batch_alter_table("problem") as batch:
        batch.add_column(sa.Column("exam_id", sa.Integer(), nullable=True))
        batch.create_index(batch.f("ix_problem_exam_id"), ["exam_id"], unique=False)
        batch.create_foreign_key("fk_problem_exam_id", "exam", ["exam_id"], ["exam_id"])

    op.create_table(
        "exam_draft",
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("problem_id", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["exam_attempt.attempt_id"]),
        sa.ForeignKeyConstraint(["problem_id"], ["problem.problem_id"]),
        sa.PrimaryKeyConstraint("attempt_id", "problem_id"),
    )

    with op.batch_alter_table("submission") as batch:
        batch.add_column(sa.Column("exam_attempt_id", sa.Integer(), nullable=True))
        batch.create_index(
            batch.f("ix_submission_exam_attempt_id"), ["exam_attempt_id"], unique=False
        )
        batch.create_foreign_key(
            "fk_submission_exam_attempt_id", "exam_attempt", ["exam_attempt_id"], ["attempt_id"]
        )

    with op.batch_alter_table("course") as batch:
        batch.add_column(sa.Column(
            "exam_weight_percent", sa.Integer(), nullable=False, server_default="0",
        ))


def downgrade() -> None:
    with op.batch_alter_table("course") as batch:
        batch.drop_column("exam_weight_percent")

    with op.batch_alter_table("submission") as batch:
        batch.drop_constraint("fk_submission_exam_attempt_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_submission_exam_attempt_id"))
        batch.drop_column("exam_attempt_id")

    op.drop_table("exam_draft")

    with op.batch_alter_table("problem") as batch:
        batch.drop_constraint("fk_problem_exam_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_problem_exam_id"))
        batch.drop_column("exam_id")

    op.drop_table("exam_allowance")
    op.drop_index(op.f("ix_exam_attempt_student_id"), table_name="exam_attempt")
    op.drop_index(op.f("ix_exam_attempt_exam_id"), table_name="exam_attempt")
    op.drop_table("exam_attempt")
    op.drop_index(op.f("ix_exam_course_id"), table_name="exam")
    op.drop_table("exam")
