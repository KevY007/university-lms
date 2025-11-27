"""remove_is_active_from_registered_courses

Revision ID: 4f82995beedb
Revises: b8bced23ac02
Create Date: 2025-11-28 02:03:34.490515

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4f82995beedb'
down_revision: Union[str, None] = 'b8bced23ac02'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove is_active column from registered_courses table
    op.drop_column('registered_courses', 'is_active')


def downgrade() -> None:
    # Re-add is_active column with default True for rollback
    op.add_column('registered_courses', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))
