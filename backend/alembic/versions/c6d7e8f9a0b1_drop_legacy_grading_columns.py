"""drop legacy grading columns, make problem.signature NOT NULL

Task 7 của docs/proposals/unified-function-signature.md: mọi đề đã chấm theo chữ ký hàm
chung nên bỏ các cột của cách chấm cũ:
- ``problem.start_format_code``, ``problem.starter_codes`` (starter code nhập tay; nay
  sinh từ ``signature``);
- ``testcase.input_type``, ``testcase.expected_output_type`` (chế độ stdin/stdout đã bỏ,
  testcase luôn là mảng đối số JSON + giá trị JSON).

``problem.signature`` thành NOT NULL. Migration từ chối chạy nếu còn đề chưa có chữ ký
(NULL hoặc JSON ``null``): phải xoá đề cũ và import lại trước theo
docs/problem-data-reset-guide.md, nếu không dữ liệu cũ sẽ mất mà không có đường quay lại.

Revision ID: c6d7e8f9a0b1
Revises: b5c6d7e8f9a0
Create Date: 2026-12-05 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'c6d7e8f9a0b1'
down_revision: Union[str, Sequence[str], None] = 'b5c6d7e8f9a0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def count_problems_without_signature(connection) -> int:
    """Số đề chưa có chữ ký. Cột JSON nhận ``None`` của Python thành JSON ``null`` chứ
    không phải SQL NULL, nên phải đếm cả hai."""
    return connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM problem "
            "WHERE signature IS NULL OR CAST(signature AS TEXT) = 'null'"
        )
    ).scalar_one()


def upgrade() -> None:
    """Upgrade schema."""
    remaining = count_problems_without_signature(op.get_bind())
    if remaining:
        raise RuntimeError(
            f"Còn {remaining} đề chưa có chữ ký hàm (problem.signature NULL). Xoá đề cũ"
            " bằng `python -m tools.clear_problems --yes` và import lại theo"
            " docs/problem-data-reset-guide.md rồi mới chạy migration này."
        )

    with op.batch_alter_table('problem') as batch:
        batch.alter_column('signature', existing_type=sa.JSON(), nullable=False)
        batch.drop_column('starter_codes')
        batch.drop_column('start_format_code')

    with op.batch_alter_table('testcase') as batch:
        batch.drop_column('expected_output_type')
        batch.drop_column('input_type')


def downgrade() -> None:
    """Downgrade schema.

    Thêm lại các cột với giá trị mặc định (starter code rỗng, testcase JSON); nội dung
    starter code cũ không khôi phục được.
    """
    with op.batch_alter_table('testcase') as batch:
        batch.add_column(sa.Column(
            'input_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False,
            server_default='json_args',
        ))
        batch.add_column(sa.Column(
            'expected_output_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False,
            server_default='json',
        ))

    with op.batch_alter_table('problem') as batch:
        batch.add_column(sa.Column(
            'start_format_code', sqlmodel.sql.sqltypes.AutoString(), nullable=False,
            server_default='',
        ))
        batch.add_column(sa.Column(
            'starter_codes', sa.JSON(), nullable=False, server_default='{}',
        ))
        batch.alter_column('signature', existing_type=sa.JSON(), nullable=True)
