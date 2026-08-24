"""add weekly course feedback table

Revision ID: v1w2x3y4z5a6
Revises: u1v2w3x4y5z6
Create Date: 2026-05-22
"""
from alembic import op
import sqlalchemy as sa

revision = "v1w2x3y4z5a6"
down_revision = "u1v2w3x4y5z6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "weekly_course_feedbacks",
        sa.Column("id",               sa.Integer(),    nullable=False),
        sa.Column("created_at",       sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at",       sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("student_id",       sa.Integer(),    nullable=True),
        sa.Column("course_id",        sa.Integer(),    nullable=False),
        sa.Column("week_start",       sa.Date(),       nullable=False),
        sa.Column("rating_overall",   sa.Float(),      nullable=False),
        sa.Column("rating_clarity",   sa.Float(),      nullable=False),
        sa.Column("rating_engagement",sa.Float(),      nullable=False),
        sa.Column("rating_pace",      sa.Float(),      nullable=False),
        sa.Column("difficulty_level", sa.String(20),   nullable=True),
        sa.Column("feedback_text",    sa.Text(),       nullable=True),
        sa.Column("sentiment_score",  sa.Float(),      nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"],    ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"],  ["courses.id"],  ondelete="CASCADE"),
        sa.UniqueConstraint("student_id", "course_id", "week_start", name="uq_weekly_feedback_once"),
    )
    op.create_index("ix_weekly_fb_student_id", "weekly_course_feedbacks", ["student_id"])
    op.create_index("ix_weekly_fb_course_id",  "weekly_course_feedbacks", ["course_id"])
    op.create_index("ix_weekly_fb_week_start", "weekly_course_feedbacks", ["week_start"])


def downgrade() -> None:
    op.drop_index("ix_weekly_fb_week_start", table_name="weekly_course_feedbacks")
    op.drop_index("ix_weekly_fb_course_id",  table_name="weekly_course_feedbacks")
    op.drop_index("ix_weekly_fb_student_id", table_name="weekly_course_feedbacks")
    op.drop_table("weekly_course_feedbacks")
