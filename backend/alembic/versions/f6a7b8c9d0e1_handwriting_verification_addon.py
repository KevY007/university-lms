"""handwriting verification add-on: per-institution entitlement and restored tables

Re-introduces the handwriting forensics tables dropped by a9b8c7d6e5f4, this time tenant-owned
(``institution_id``, cascade on institution delete), plus:

* ``institutions.addons`` (JSON list of enabled add-on keys, default ``[]``): the platform
  administrator enables handwriting verification per institution; it is OFF for everyone by default.
* ``assignments.requires_handwriting`` and ``assignment_submissions.preprocessing_metadata``.

The tables are empty after this migration (there is nothing to backfill); ``forensics_settings`` is one
row per institution, created lazily by the API.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inst_col() -> sa.Column:
    return sa.Column("institution_id", sa.Integer(), sa.ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    # ── per-institution add-ons ────────────────────────────────────────────
    op.add_column(
        "institutions",
        sa.Column("addons", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )

    # ── assignment columns ─────────────────────────────────────────────────
    op.add_column(
        "assignments",
        sa.Column("requires_handwriting", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("assignment_submissions", sa.Column("preprocessing_metadata", sa.Text(), nullable=True))

    # ── handwriting baseline samples ───────────────────────────────────────
    op.create_table(
        "handwriting_baseline_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        _inst_col(),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sample_number", sa.Integer(), nullable=False),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("course_uploads.id", ondelete="CASCADE"), nullable=True),
        sa.Column("quality_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("preprocessing_status", sa.String(length=50), nullable=False, server_default="pending"),
        sa.Column("image_dimensions", sa.String(length=50), nullable=True),
        sa.Column("dpi", sa.Integer(), nullable=True),
        sa.Column("embedding_vector_json", sa.Text(), nullable=True),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_handwriting_baseline_samples_id", "handwriting_baseline_samples", ["id"])
    op.create_index("ix_handwriting_baseline_samples_institution_id", "handwriting_baseline_samples", ["institution_id"])
    op.create_index("idx_baseline_student", "handwriting_baseline_samples", ["student_id"])
    op.create_index(
        "idx_baseline_sample_num", "handwriting_baseline_samples", ["student_id", "sample_number"], unique=True
    )

    # ── writer verification results ────────────────────────────────────────
    op.create_table(
        "writer_verification_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        _inst_col(),
        sa.Column(
            "submission_id", sa.Integer(), sa.ForeignKey("assignment_submissions.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("similarity_score", sa.Numeric(5, 4), nullable=False),
        sa.Column("confidence_level", sa.String(length=50), nullable=False),
        sa.Column("baseline_comparison_count", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_writer_verification_results_id", "writer_verification_results", ["id"])
    op.create_index("ix_writer_verification_results_institution_id", "writer_verification_results", ["institution_id"])
    op.create_index("idx_writer_verification_submission", "writer_verification_results", ["submission_id"])
    op.create_index("idx_writer_verification_flagged", "writer_verification_results", ["flagged"])

    # ── forensics settings (one row per institution, created lazily) ───────
    op.create_table(
        "forensics_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        _inst_col(),
        sa.Column("plagiarism_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.85"),
        sa.Column("writer_verification_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.60"),
        sa.Column("writer_flag_threshold", sa.Numeric(4, 2), nullable=False, server_default="0.35"),
        sa.Column("auto_analyze_on_submission", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("require_baseline_samples", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("min_baseline_samples", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("institution_id", name="uq_forensics_settings_institution"),
    )
    op.create_index("ix_forensics_settings_id", "forensics_settings", ["id"])
    op.create_index("ix_forensics_settings_institution_id", "forensics_settings", ["institution_id"])


def downgrade() -> None:
    op.drop_table("forensics_settings")
    op.drop_table("writer_verification_results")
    op.drop_table("handwriting_baseline_samples")
    op.drop_column("assignment_submissions", "preprocessing_metadata")
    op.drop_column("assignments", "requires_handwriting")
    op.drop_column("institutions", "addons")
