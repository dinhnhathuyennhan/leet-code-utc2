"""add streak days and daily problem

Nền dữ liệu của lửa cá nhân và bài hôm nay (docs/proposals/practice-roadmap.md, mục 6):
bảng ``streak_day`` và ``daily_problem``.

Dữ liệu cũ:
- nạp thêm ``problem_solve`` cho bài nộp ``accepted`` mà giai đoạn 1 ghi sót;
- đặt ``counts_for_streak = false`` cho mọi bài đã giải, nên lửa của mọi người bắt đầu từ 0.

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2027-01-01 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8f9a0b1c2d3'
down_revision: Union[str, Sequence[str], None] = 'd7e8f9a0b1c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Khai báo tối thiểu để đọc/ghi dữ liệu, không import model của ứng dụng (model sẽ còn đổi).
_problem = sa.table(
    'problem',
    sa.column('problem_id', sa.Integer),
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


def _backfill_missing_solves() -> None:
    """Thêm cặp sinh viên và bài nguồn đã ``accepted`` mà chưa có; dòng đã có giữ nguyên."""
    solved_problem_id = sa.func.coalesce(_problem.c.source_problem_id, _problem.c.problem_id)
    accepted = (
        sa.select(
            _submission.c.student_id.label('student_id'),
            solved_problem_id.label('problem_id'),
            sa.func.min(_submission.c.submitted_datetime).label('first_solved_at'),
        )
        .join_from(_submission, _problem, _submission.c.problem_id == _problem.c.problem_id)
        .where(_submission.c.status == 'accepted')
        .group_by(_submission.c.student_id, solved_problem_id)
        .subquery()
    )
    recorded = sa.exists().where(
        _problem_solve.c.student_id == accepted.c.student_id,
        _problem_solve.c.problem_id == accepted.c.problem_id,
    )
    op.execute(
        _problem_solve.insert().from_select(
            ['student_id', 'problem_id', 'first_solved_at', 'counts_for_streak'],
            sa.select(
                accepted.c.student_id,
                accepted.c.problem_id,
                accepted.c.first_solved_at,
                sa.false(),
            ).where(~recorded),
        )
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'streak_day',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('late', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['student_id'], ['user.user_id']),
        sa.PrimaryKeyConstraint('student_id', 'day'),
    )
    op.create_table(
        'daily_problem',
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('problem_id', sa.Integer(), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(['student_id'], ['user.user_id']),
        sa.ForeignKeyConstraint(['problem_id'], ['problem.problem_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('student_id', 'day'),
    )
    op.create_index('ix_daily_problem_problem_id', 'daily_problem', ['problem_id'])

    _backfill_missing_solves()
    op.execute(_problem_solve.update().values(counts_for_streak=sa.false()))


def downgrade() -> None:
    """Downgrade schema. Ngày lửa và bài hôm nay bị xoá; ``counts_for_streak`` giữ nguyên."""
    op.drop_index('ix_daily_problem_problem_id', table_name='daily_problem')
    op.drop_table('daily_problem')
    op.drop_table('streak_day')
