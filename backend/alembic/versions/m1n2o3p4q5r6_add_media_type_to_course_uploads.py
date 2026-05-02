"""add media_type to course_uploads

Revision ID: m1n2o3p4q5r6
Revises: k1l2m3n4o5p6
Create Date: 2026-05-02 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'm1n2o3p4q5r6'
down_revision: Union[str, None] = 'g2h3i4j5k6l7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

media_type_enum = sa.Enum('document', 'video', 'audio', 'image', name='mediatype')


def upgrade() -> None:
    media_type_enum.create(op.get_bind(), checkfirst=True)
    op.add_column(
        'course_uploads',
        sa.Column('media_type', media_type_enum, nullable=False, server_default='document'),
    )


def downgrade() -> None:
    op.drop_column('course_uploads', 'media_type')
    media_type_enum.drop(op.get_bind(), checkfirst=True)
