"""remove handwriting forensics

Drops the handwriting baseline, writer-verification and forensics-settings tables
and the handwriting-only columns. Typed-document plagiarism detection is kept:
`plagiarism_checks`, `assignments.requires_typed_plagiarism` and the
`assignment_submissions` ocr/forensic status columns stay.

Revision ID: a9b8c7d6e5f4
Revises: z2a3b4c5d6e7
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a9b8c7d6e5f4"
down_revision = "z2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS writer_verification_results")
    op.execute("DROP TABLE IF EXISTS handwriting_baseline_samples")
    op.execute("DROP TABLE IF EXISTS forensics_settings")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS requires_handwriting")
    op.execute("ALTER TABLE assignment_submissions DROP COLUMN IF EXISTS preprocessing_metadata")


def downgrade() -> None:
    op.add_column(
        "assignment_submissions",
        sa.Column("preprocessing_metadata", sa.Text(), nullable=True),
    )
    op.add_column(
        "assignments",
        sa.Column("requires_handwriting", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "forensics_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plagiarism_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.85"),
        sa.Column("writer_verification_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.60"),
        sa.Column("writer_flag_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.35"),
        sa.Column("auto_analyze_on_submission", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("require_baseline_samples", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("min_baseline_samples", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "handwriting_baseline_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sample_number", sa.Integer(), nullable=False),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("course_uploads.id", ondelete="CASCADE"), nullable=True),
        sa.Column("quality_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("preprocessing_status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("image_dimensions", sa.String(50), nullable=True),
        sa.Column("dpi", sa.Integer(), nullable=True),
        sa.Column("embedding_vector_json", sa.Text(), nullable=True),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "writer_verification_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("assignment_submissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("similarity_score", sa.Numeric(5, 4), nullable=False),
        sa.Column("confidence_level", sa.String(50), nullable=False),
        sa.Column("baseline_comparison_count", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
