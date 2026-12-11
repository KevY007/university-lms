"""draft/publish status, tutor citations, course announcements

- quizzes.status / assignments.status: 'draft' or 'published' (existing rows become published)
- chat_messages.sources: JSON citations stored with assistant replies
- announcements: per-course announcements

Revision ID: c3d4e5f6a7b8
Revises: a9b8c7d6e5f4
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c3d4e5f6a7b8"
down_revision = "a9b8c7d6e5f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("quizzes", sa.Column("status", sa.String(20), nullable=False, server_default="published"))
    op.add_column("assignments", sa.Column("status", sa.String(20), nullable=False, server_default="published"))
    op.add_column("chat_messages", sa.Column("sources", sa.Text(), nullable=True))
    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_announcements_course_created", "announcements", ["course_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_announcements_course_created", table_name="announcements")
    op.drop_table("announcements")
    op.drop_column("chat_messages", "sources")
    op.drop_column("assignments", "status")
    op.drop_column("quizzes", "status")
