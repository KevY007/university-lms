"""remove_is_active_from_quizzes_and_assignments

Revision ID: b8bced23ac02
Revises: 35aec3276ae8
Create Date: 2025-11-28 01:50:50.425021

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8bced23ac02'
down_revision: Union[str, None] = '35aec3276ae8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove is_active column from quiz and assignment tables
    op.drop_column('quizzes', 'is_active')
    op.drop_column('quiz_questions', 'is_active')
    op.drop_column('quiz_options', 'is_active')
    op.drop_column('assignments', 'is_active')


def downgrade() -> None:
    # Re-add is_active columns with default True for rollback
    op.add_column('assignments', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('quiz_options', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('quiz_questions', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('quizzes', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
