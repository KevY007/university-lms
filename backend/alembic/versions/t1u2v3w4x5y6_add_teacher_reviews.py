"""add teacher reviews and disputes tables

Revision ID: t1u2v3w4x5y6
Revises: s1t2u3v4w5x6
Create Date: 2026-05-22 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 't1u2v3w4x5y6'
down_revision = 's1t2u3v4w5x6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'teacher_reviews',
        sa.Column('id',                  sa.Integer(),     primary_key=True, autoincrement=True, index=True),
        sa.Column('teacher_id',          sa.Integer(),     sa.ForeignKey('users.id',   ondelete='CASCADE'),   nullable=False, index=True),
        sa.Column('course_id',           sa.Integer(),     sa.ForeignKey('courses.id', ondelete='CASCADE'),   nullable=False, index=True),
        sa.Column('reviewer_id',         sa.Integer(),     sa.ForeignKey('users.id',   ondelete='SET NULL'),  nullable=True,  index=True),
        sa.Column('semester',            sa.String(20),    nullable=False),
        sa.Column('year',                sa.Integer(),     nullable=False),
        sa.Column('rating_overall',      sa.Float(),       nullable=False),
        sa.Column('rating_clarity',      sa.Float(),       nullable=False),
        sa.Column('rating_knowledge',    sa.Float(),       nullable=False),
        sa.Column('rating_engagement',   sa.Float(),       nullable=False),
        sa.Column('rating_support',      sa.Float(),       nullable=False),
        sa.Column('rating_communication',sa.Float(),       nullable=False),
        sa.Column('rating_practical',    sa.Float(),       nullable=False),
        sa.Column('review_text',         sa.Text(),        nullable=True),
        sa.Column('sentiment_score',     sa.Float(),       nullable=True),
        sa.Column('ai_anomaly_score',    sa.Float(),       nullable=True),
        sa.Column('is_spam',             sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('is_verified_student', sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('moderation_status',   sa.String(20),    nullable=False, server_default='pending', index=True),
        sa.Column('admin_notes',         sa.Text(),        nullable=True),
        sa.Column('sessions_at_review',  sa.Integer(),     nullable=False, server_default='0'),
        sa.Column('created_at',          sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at',          sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('reviewer_id', 'course_id', 'semester', 'year', name='uq_review_once_per_course_sem'),
    )

    op.create_table(
        'review_disputes',
        sa.Column('id',             sa.Integer(),  primary_key=True, autoincrement=True, index=True),
        sa.Column('review_id',      sa.Integer(),  sa.ForeignKey('teacher_reviews.id', ondelete='CASCADE'),  nullable=False, index=True),
        sa.Column('teacher_id',     sa.Integer(),  sa.ForeignKey('users.id',           ondelete='CASCADE'),  nullable=False, index=True),
        sa.Column('reason',         sa.Text(),     nullable=False),
        sa.Column('defense_text',   sa.Text(),     nullable=True),
        sa.Column('status',         sa.String(30), nullable=False, server_default='open', index=True),
        sa.Column('admin_notes',    sa.Text(),     nullable=True),
        sa.Column('resolved_by_id', sa.Integer(),  sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('resolved_at',    sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at',     sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at',     sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table('review_disputes')
    op.drop_table('teacher_reviews')
