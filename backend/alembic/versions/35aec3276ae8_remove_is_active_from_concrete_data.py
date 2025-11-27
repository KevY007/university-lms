"""remove_is_active_from_concrete_data

Revision ID: 35aec3276ae8
Revises: a2402a068c5d
Create Date: 2025-11-28 01:14:37.905995

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '35aec3276ae8'
down_revision: Union[str, None] = 'a2402a068c5d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove is_active column from concrete data tables
    # These tables should use hard delete, not soft delete
    op.drop_column('quiz_submissions', 'is_active')
    op.drop_column('quiz_submission_answers', 'is_active')
    op.drop_column('assignment_submissions', 'is_active')
    op.drop_column('course_uploads', 'is_active')


def downgrade() -> None:
    # Re-add is_active columns with default True for rollback
    op.add_column('course_uploads', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('assignment_submissions', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('quiz_submission_answers', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('quiz_submissions', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
