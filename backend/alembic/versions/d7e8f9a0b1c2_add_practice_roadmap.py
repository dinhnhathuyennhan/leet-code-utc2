"""add practice roadmap tables, problem source link and submission grading snapshot

Nền dữ liệu của khu luyện tập (docs/proposals/practice-roadmap.md, mục 6):
- ``problem``: ``source_problem_id`` (bài nguồn của bản sao trong lớp), ``practice_enabled``,
  ``testcases_updated_at``;
- ``submission``: ``total_testcases`` (tổng testcase lúc chấm), ``queued_at``;
- bảng ``roadmap_stage``, ``roadmap_item``, ``problem_solve``, ``student_stage``.

Dữ liệu cũ:
- nối bản sao trong lớp và trong bài kiểm tra với bài ngân hàng có cùng nội dung, chỉ khi khớp đúng một bài;
- nạp ``problem_solve`` từ bài nộp ``accepted`` với ``counts_for_streak = false``, để bài đã
  giải trước đây được tính tiến độ nhưng không cho lửa.

Revision ID: d7e8f9a0b1c2
Revises: a1e2b3c4d5f6
Create Date: 2026-12-31 10:00:00.000000

"""
import json
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any, Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7e8f9a0b1c2'
down_revision: Union[str, Sequence[str], None] = 'a1e2b3c4d5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SOURCE_FK = 'problem_source_problem_id_fkey'

# Khai báo tối thiểu để đọc/ghi dữ liệu, không import model của ứng dụng (model sẽ còn đổi).
_problem = sa.table(
    'problem',
    sa.column('problem_id', sa.Integer),
    sa.column('lesson_id', sa.Integer),
    sa.column('exam_id', sa.Integer),
    sa.column('title', sa.String),
    sa.column('description', sa.String),
    sa.column('constraints', sa.String),
    sa.column('function_name', sa.String),
    sa.column('signature', sa.JSON),
    sa.column('source_problem_id', sa.Integer),
)
_submission = sa.table(
    'submission',
    sa.column('problem_id', sa.Integer),
    sa.column('student_id'),
    sa.column('status', sa.String),
    sa.column('submitted_datetime'),
)
_problem_solve = sa.table(
    'problem_solve',
    sa.column('student_id'),
    sa.column('problem_id', sa.Integer),
    sa.column('first_solved_at'),
    sa.column('counts_for_streak', sa.Boolean),
)


def _normalized_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def content_identity(row: Mapping[str, Any]) -> str:
    """Bản sao của ``problem_content_identity`` tại thời điểm viết migration."""
    function_name = row["function_name"]
    signature = row["signature"]
    if not function_name and isinstance(signature, Mapping):
        function_name = signature.get("function_name")
    identity = {
        "title": _normalized_text(row["title"]),
        "description": _normalized_text(row["description"]),
        "constraints": _normalized_text(row["constraints"]),
        "function_name": _normalized_text(function_name),
    }
    return json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def match_copies(
    bank_rows: Iterable[Mapping[str, Any]], copy_rows: Iterable[Mapping[str, Any]]
) -> dict[int, int]:
    """Map ``problem_id`` của bản sao -> bài ngân hàng cùng nội dung.

    Bản sao khớp 0 hoặc nhiều bài ngân hàng thì bỏ qua, vì không biết chắc nguồn.
    """
    bank_ids: dict[str, list[int]] = {}
    for row in bank_rows:
        bank_ids.setdefault(content_identity(row), []).append(row["problem_id"])
    matches = {}
    for row in copy_rows:
        candidates = bank_ids.get(content_identity(row), [])
        if len(candidates) == 1:
            matches[row["problem_id"]] = candidates[0]
    return matches


def link_copies(connection) -> None:
    """Ghi ``source_problem_id`` cho các bản sao cũ trong lớp và bài kiểm tra."""
    rows = connection.execute(
        sa.select(*(column for column in _problem.c if column.name != 'source_problem_id'))
    ).mappings().all()
    matches = match_copies(
        [row for row in rows if row["lesson_id"] is None and row["exam_id"] is None],
        [row for row in rows if row["lesson_id"] is not None or row["exam_id"] is not None],
    )
    if matches:
        connection.execute(
            sa.update(_problem)
            .where(_problem.c.problem_id == sa.bindparam('copy_id'))
            .values(source_problem_id=sa.bindparam('bank_id')),
            [{"copy_id": copy_id, "bank_id": bank_id} for copy_id, bank_id in matches.items()],
        )


def backfill_solves(connection) -> None:
    """Nạp ``problem_solve`` từ bài nộp ``accepted``, sau khi đã nối bản sao với bài nguồn.

    Mỗi cặp sinh viên và bài nguồn (không có nguồn thì chính bài đó) một dòng, lấy giờ nộp
    sớm nhất. Điểm giảng viên sửa tay không được tính là đã giải.
    """
    solved_problem_id = sa.func.coalesce(_problem.c.source_problem_id, _problem.c.problem_id)
    connection.execute(
        _problem_solve.insert().from_select(
            ['student_id', 'problem_id', 'first_solved_at', 'counts_for_streak'],
            sa.select(
                _submission.c.student_id,
                solved_problem_id,
                sa.func.min(_submission.c.submitted_datetime),
                sa.false(),
            )
            .join_from(_submission, _problem, _submission.c.problem_id == _problem.c.problem_id)
            .where(_submission.c.status == 'accepted')
            .group_by(_submission.c.student_id, solved_problem_id),
        )
    )


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('problem') as batch:
        batch.add_column(sa.Column('source_problem_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column(
            'practice_enabled', sa.Boolean(), nullable=False, server_default=sa.true(),
        ))
        batch.add_column(sa.Column(
            'testcases_updated_at', sa.DateTime(timezone=True), nullable=True,
        ))
        batch.create_foreign_key(
            SOURCE_FK, 'problem', ['source_problem_id'], ['problem_id'], ondelete='SET NULL',
        )
    op.create_index('ix_problem_source_problem_id', 'problem', ['source_problem_id'])

    op.add_column('submission', sa.Column('total_testcases', sa.Integer(), nullable=True))
    op.add_column(
        'submission', sa.Column('queued_at', sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        'roadmap_stage',
        sa.Column('stage_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('title_vi', sa.String(length=255), nullable=False),
        sa.Column('title_en', sa.String(length=255), nullable=False),
        sa.Column('summary_vi', sa.String(), nullable=False),
        sa.Column('summary_en', sa.String(), nullable=False),
        sa.Column('reading_vi', sa.String(), nullable=False),
        sa.Column('reading_en', sa.String(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.PrimaryKeyConstraint('stage_id'),
    )
    op.create_table(
        'roadmap_item',
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('stage_id', sa.Integer(), nullable=False),
        sa.Column('problem_id', sa.Integer(), nullable=False),
        sa.Column('section', sa.String(length=20), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['stage_id'], ['roadmap_stage.stage_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['problem_id'], ['problem.problem_id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('item_id'),
        sa.UniqueConstraint('problem_id', name='uq_roadmap_item_problem'),
    )
    op.create_index('ix_roadmap_item_stage_id', 'roadmap_item', ['stage_id'])
    op.create_table(
        'problem_solve',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('problem_id', sa.Integer(), nullable=False),
        sa.Column('first_solved_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('counts_for_streak', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['student_id'], ['user.user_id']),
        sa.ForeignKeyConstraint(['problem_id'], ['problem.problem_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id', 'problem_id'),
    )
    op.create_index('ix_problem_solve_problem_id', 'problem_solve', ['problem_id'])
    op.create_table(
        'student_stage',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('stage_id', sa.Integer(), nullable=False),
        sa.Column('unlocked_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('passed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('passed_via', sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(['student_id'], ['user.user_id']),
        sa.ForeignKeyConstraint(['stage_id'], ['roadmap_stage.stage_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id', 'stage_id'),
    )
    op.create_index('ix_student_stage_stage_id', 'student_stage', ['stage_id'])

    connection = op.get_bind()
    link_copies(connection)
    backfill_solves(connection)


def downgrade() -> None:
    """Downgrade schema. Lộ trình và tiến độ luyện tập bị xoá; bài nộp giữ nguyên."""
    op.drop_index('ix_student_stage_stage_id', table_name='student_stage')
    op.drop_table('student_stage')
    op.drop_index('ix_problem_solve_problem_id', table_name='problem_solve')
    op.drop_table('problem_solve')
    op.drop_index('ix_roadmap_item_stage_id', table_name='roadmap_item')
    op.drop_table('roadmap_item')
    op.drop_table('roadmap_stage')

    op.drop_column('submission', 'queued_at')
    op.drop_column('submission', 'total_testcases')

    op.drop_index('ix_problem_source_problem_id', table_name='problem')
    with op.batch_alter_table('problem') as batch:
        batch.drop_column('testcases_updated_at')
        batch.drop_column('practice_enabled')
        batch.drop_column('source_problem_id')  # khoá ngoại của cột mất theo
