"""add_requires_handwriting_to_assignments

Revision ID: 4f2c28ffc4ee
Revises: e7f8g9h0i1j2
Create Date: 2025-12-25 19:58:56.164736

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4f2c28ffc4ee'
down_revision: Union[str, None] = 'e7f8g9h0i1j2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add requires_handwriting column to assignments table
    op.add_column('assignments', sa.Column('requires_handwriting', sa.Boolean(), nullable=False, server_default='false'))


def downgrade() -> None:
    # Remove requires_handwriting column
    op.drop_column('assignments', 'requires_handwriting')
