"""add forensics settings table

Revision ID: k1l2m3n4o5p6
Revises: 6bc881cf5ea1
Create Date: 2026-01-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'k1l2m3n4o5p6'
down_revision: Union[str, None] = '6bc881cf5ea1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create forensics_settings table
    op.create_table('forensics_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('plagiarism_threshold', sa.Numeric(4, 2), nullable=False, server_default='0.85'),
        sa.Column('writer_verification_threshold', sa.Numeric(4, 2), nullable=False, server_default='0.60'),
        sa.Column('writer_flag_threshold', sa.Numeric(4, 2), nullable=False, server_default='0.35'),
        sa.Column('auto_analyze_on_submission', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('require_baseline_samples', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('min_baseline_samples', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
    )
    
    # Insert default settings
    op.execute("""
        INSERT INTO forensics_settings 
        (plagiarism_threshold, writer_verification_threshold, writer_flag_threshold, 
         auto_analyze_on_submission, require_baseline_samples, min_baseline_samples)
        VALUES (0.85, 0.60, 0.35, true, true, 3)
    """)


def downgrade() -> None:
    op.drop_table('forensics_settings')
