"""merge heads: result_marker và login_attempt

Hai head được tạo song song trên hai nhánh:

- ``f2a3b4c5d6e7`` (submission.result_marker, LCUTC2-73), nối sau ``c4e5f6a7b8d9``.
- ``d9e8f7a6b5c4`` (merge login_attempt + ai_review_usage, LCUTC2-70), đã có trên develop.

Revision này gộp hai head lại để ``alembic upgrade head`` chạy được. Không thay đổi schema.

Revision ID: a3b4c5d6e7f8
Revises: d9e8f7a6b5c4, f2a3b4c5d6e7
Create Date: 2026-11-25 22:00:00.000000

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = 'a3b4c5d6e7f8'
down_revision: Union[str, Sequence[str], None] = ('d9e8f7a6b5c4', 'f2a3b4c5d6e7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
