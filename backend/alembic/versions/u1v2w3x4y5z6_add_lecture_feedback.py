"""add lecture feedback table

Revision ID: u1v2w3x4y5z6
Revises: t1u2v3w4x5y6
Create Date: 2026-05-22
"""
from alembic import op
import sqlalchemy as sa

revision = "u1v2w3x4y5z6"
down_revision = "t1u2v3w4x5y6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lecture_feedbacks",
        sa.Column("id",               sa.Integer(),    nullable=False),
        sa.Column("created_at",       sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at",       sa.DateTime(timezone=True), server_default=sa.text("now()"), onupdate=sa.text("now()"), nullable=False),
        sa.Column("upload_id",        sa.Integer(),    nullable=False),
        sa.Column("student_id",       sa.Integer(),    nullable=True),
        sa.Column("course_id",        sa.Integer(),    nullable=False),
        sa.Column("rating_overall",   sa.Float(),      nullable=False),
        sa.Column("rating_clarity",   sa.Float(),      nullable=False),
        sa.Column("rating_pace",      sa.Float(),      nullable=False),
        sa.Column("rating_usefulness",sa.Float(),      nullable=False),
        sa.Column("difficulty_level", sa.String(20),   nullable=True),
        sa.Column("feedback_text",    sa.Text(),       nullable=True),
        sa.Column("sentiment_score",  sa.Float(),      nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["upload_id"],  ["course_uploads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"],          ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"],  ["courses.id"],        ondelete="CASCADE"),
        sa.UniqueConstraint("student_id", "upload_id", name="uq_one_feedback_per_lecture"),
    )
    op.create_index("ix_lecture_feedbacks_upload_id",  "lecture_feedbacks", ["upload_id"])
    op.create_index("ix_lecture_feedbacks_student_id", "lecture_feedbacks", ["student_id"])
    op.create_index("ix_lecture_feedbacks_course_id",  "lecture_feedbacks", ["course_id"])


def downgrade() -> None:
    op.drop_index("ix_lecture_feedbacks_course_id",  table_name="lecture_feedbacks")
    op.drop_index("ix_lecture_feedbacks_student_id", table_name="lecture_feedbacks")
    op.drop_index("ix_lecture_feedbacks_upload_id",  table_name="lecture_feedbacks")
    op.drop_table("lecture_feedbacks")
