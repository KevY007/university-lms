"""add difficulty fields and CLO tables

Revision ID: o1p2q3r4s5t6
Revises: n1o2p3q4r5s6
Create Date: 2026-05-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'o1p2q3r4s5t6'
down_revision: Union[str, None] = 'n1o2p3q4r5s6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add difficulty to quizzes
    op.add_column('quizzes', sa.Column('difficulty', sa.String(20), nullable=True, server_default='Medium'))

    # Add difficulty to assignments
    op.add_column('assignments', sa.Column('difficulty', sa.String(20), nullable=True, server_default='Medium'))

    # Course objectives (CLO) table
    op.create_table(
        'course_objectives',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('course_id', sa.Integer(), sa.ForeignKey('courses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('code', sa.String(20), nullable=False),        # e.g. "CLO-1"
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('weight', sa.Numeric(5, 2), nullable=False, server_default='1.00'),
    )
    op.create_index('ix_course_objectives_id', 'course_objectives', ['id'])
    op.create_index('ix_course_objectives_course_id', 'course_objectives', ['course_id'])

    # Quiz ↔ CLO junction
    op.create_table(
        'quiz_clos',
        sa.Column('quiz_id', sa.Integer(), sa.ForeignKey('quizzes.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('clo_id', sa.Integer(), sa.ForeignKey('course_objectives.id', ondelete='CASCADE'), primary_key=True),
    )

    # Assignment ↔ CLO junction
    op.create_table(
        'assignment_clos',
        sa.Column('assignment_id', sa.Integer(), sa.ForeignKey('assignments.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('clo_id', sa.Integer(), sa.ForeignKey('course_objectives.id', ondelete='CASCADE'), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table('assignment_clos')
    op.drop_table('quiz_clos')
    op.drop_index('ix_course_objectives_course_id', table_name='course_objectives')
    op.drop_index('ix_course_objectives_id', table_name='course_objectives')
    op.drop_table('course_objectives')
    op.drop_column('assignments', 'difficulty')
    op.drop_column('quizzes', 'difficulty')
