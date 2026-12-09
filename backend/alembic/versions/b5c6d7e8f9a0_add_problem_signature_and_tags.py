"""add problem.signature, tag, problem_tag

Chấm bài theo chữ ký hàm chung (docs/proposals/unified-function-signature.md):
- ``problem.signature`` (JSON, nullable): đề cũ chưa có chữ ký cho tới khi bị xoá và
  import lại theo định dạng mới; task dọn dẹp sau đó mới đổi thành NOT NULL.
- Bảng ``tag`` (danh sách chủ đề cố định, nạp sẵn 16 tag v1) và bảng nối ``problem_tag``
  (xoá đề thì tag của đề tự mất nhờ ON DELETE CASCADE).

Revision ID: b5c6d7e8f9a0
Revises: a3b4c5d6e7f8
Create Date: 2026-12-05 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5c6d7e8f9a0'
down_revision: Union[str, Sequence[str], None] = 'a3b4c5d6e7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (slug, name_vi, name_en) theo thứ tự hiển thị
TAGS_V1 = [
    ("array", "Mảng", "Array"),
    ("string", "Chuỗi", "String"),
    ("hash-table", "Bảng băm", "Hash Table"),
    ("math", "Toán", "Math"),
    ("sorting", "Sắp xếp", "Sorting"),
    ("two-pointers", "Hai con trỏ", "Two Pointers"),
    ("stack", "Ngăn xếp", "Stack"),
    ("queue", "Hàng đợi", "Queue"),
    ("linked-list", "Danh sách liên kết", "Linked List"),
    ("tree", "Cây", "Tree"),
    ("graph", "Đồ thị", "Graph"),
    ("recursion", "Đệ quy", "Recursion"),
    ("dynamic-programming", "Quy hoạch động", "Dynamic Programming"),
    ("greedy", "Tham lam", "Greedy"),
    ("binary-search", "Tìm kiếm nhị phân", "Binary Search"),
    ("simulation", "Mô phỏng", "Simulation"),
]


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('problem', sa.Column('signature', sa.JSON(), nullable=True))

    tag = op.create_table(
        'tag',
        sa.Column('tag_id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=50), nullable=False),
        sa.Column('name_vi', sa.String(length=100), nullable=False),
        sa.Column('name_en', sa.String(length=100), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('tag_id'),
        sa.UniqueConstraint('slug', name='uq_tag_slug'),
    )
    op.create_table(
        'problem_tag',
        sa.Column('problem_id', sa.Integer(), nullable=False),
        sa.Column('tag_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['problem_id'], ['problem.problem_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['tag.tag_id']),
        sa.PrimaryKeyConstraint('problem_id', 'tag_id'),
    )
    op.create_index('ix_problem_tag_tag_id', 'problem_tag', ['tag_id'])

    op.bulk_insert(tag, [
        {"slug": slug, "name_vi": name_vi, "name_en": name_en, "sort_order": order}
        for order, (slug, name_vi, name_en) in enumerate(TAGS_V1, start=1)
    ])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_problem_tag_tag_id', table_name='problem_tag')
    op.drop_table('problem_tag')
    op.drop_table('tag')
    op.drop_column('problem', 'signature')
