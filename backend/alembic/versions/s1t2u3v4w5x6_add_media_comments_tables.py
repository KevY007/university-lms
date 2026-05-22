"""add media comments tables

Revision ID: s1t2u3v4w5x6
Revises: r1s2t3u4v5w6
Create Date: 2026-05-22 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 's1t2u3v4w5x6'
down_revision = 'r1s2t3u4v5w6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'media_comments',
        sa.Column('id',                sa.Integer(),     primary_key=True, autoincrement=True, index=True),
        sa.Column('upload_id',         sa.Integer(),     sa.ForeignKey('course_uploads.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('author_id',         sa.Integer(),     sa.ForeignKey('users.id',          ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('parent_id',         sa.Integer(),     sa.ForeignKey('media_comments.id', ondelete='CASCADE'), nullable=True,  index=True),
        sa.Column('content',           sa.Text(),        nullable=False),
        sa.Column('is_pinned',         sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('is_deleted',        sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('is_highlighted',    sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('like_count',        sa.Integer(),     nullable=False, server_default='0'),
        sa.Column('author_name_snap',  sa.String(255),   nullable=True),
        sa.Column('author_role_snap',  sa.String(50),    nullable=True),
        sa.Column('created_at',        sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at',        sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        'media_comment_likes',
        sa.Column('id',         sa.Integer(), primary_key=True, autoincrement=True, index=True),
        sa.Column('comment_id', sa.Integer(), sa.ForeignKey('media_comments.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id',    sa.Integer(), sa.ForeignKey('users.id',          ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('comment_id', 'user_id', name='uq_media_comment_like'),
    )

    op.create_table(
        'media_comment_reports',
        sa.Column('id',         sa.Integer(),    primary_key=True, autoincrement=True, index=True),
        sa.Column('comment_id', sa.Integer(),    sa.ForeignKey('media_comments.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id',    sa.Integer(),    sa.ForeignKey('users.id',          ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('reason',     sa.String(500),  nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('comment_id', 'user_id', name='uq_media_comment_report'),
    )


def downgrade() -> None:
    op.drop_table('media_comment_reports')
    op.drop_table('media_comment_likes')
    op.drop_table('media_comments')
