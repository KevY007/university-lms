"""Add handwriting forensics system

Revision ID: e7f8g9h0i1j2
Revises: d0dfa6c7984e
Create Date: 2025-12-24 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e7f8g9h0i1j2'
down_revision: Union[str, None] = 'd0dfa6c7984e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create handwriting_baseline_samples table
    op.create_table('handwriting_baseline_samples',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('sample_number', sa.Integer(), nullable=False),
        sa.Column('upload_id', sa.Integer(), nullable=True),  # Made nullable - not required
        sa.Column('quality_score', sa.Numeric(5, 2), nullable=True),
        sa.Column('preprocessing_status', sa.String(length=50), nullable=False, server_default='pending'),
        sa.Column('image_dimensions', sa.String(length=50), nullable=True),
        sa.Column('dpi', sa.Integer(), nullable=True),
        sa.Column('embedding_vector_json', sa.Text(), nullable=True),
        sa.Column('is_approved', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        # Removed FK constraint for upload_id since it's now optional
    )
    op.create_index('idx_baseline_student', 'handwriting_baseline_samples', ['student_id'])
    op.create_index('idx_baseline_sample_num', 'handwriting_baseline_samples', ['student_id', 'sample_number'], unique=True)
    
    # Create plagiarism_checks table
    op.create_table('plagiarism_checks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('check_type', sa.String(length=50), nullable=False),
        sa.Column('similarity_score', sa.Numeric(5, 2), nullable=False),
        sa.Column('matched_submission_ids', sa.Text(), nullable=True),
        sa.Column('matched_snippets', sa.Text(), nullable=True),
        sa.Column('flagged', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['submission_id'], ['assignment_submissions.id'], ondelete='CASCADE'),
    )
    op.create_index('idx_plagiarism_submission', 'plagiarism_checks', ['submission_id'])
    op.create_index('idx_plagiarism_flagged', 'plagiarism_checks', ['flagged'])
    
    # Create writer_verification_results table
    op.create_table('writer_verification_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('similarity_score', sa.Numeric(5, 4), nullable=False),
        sa.Column('confidence_level', sa.String(length=50), nullable=False),
        sa.Column('baseline_comparison_count', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('flagged', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['submission_id'], ['assignment_submissions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
    )
    op.create_index('idx_writer_verification_submission', 'writer_verification_results', ['submission_id'])
    op.create_index('idx_writer_verification_flagged', 'writer_verification_results', ['flagged'])
    
    # Extend assignment_submissions table with OCR and forensics columns
    op.add_column('assignment_submissions', sa.Column('ocr_text', sa.Text(), nullable=True))
    op.add_column('assignment_submissions', sa.Column('ocr_confidence', sa.Numeric(5, 4), nullable=True))
    op.add_column('assignment_submissions', sa.Column('ocr_status', sa.String(length=50), nullable=False, server_default='pending'))
    op.add_column('assignment_submissions', sa.Column('preprocessing_metadata', sa.Text(), nullable=True))
    op.add_column('assignment_submissions', sa.Column('forensic_analysis_completed', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('assignment_submissions', sa.Column('forensic_analysis_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # Remove columns from assignment_submissions
    op.drop_column('assignment_submissions', 'forensic_analysis_at')
    op.drop_column('assignment_submissions', 'forensic_analysis_completed')
    op.drop_column('assignment_submissions', 'preprocessing_metadata')
    op.drop_column('assignment_submissions', 'ocr_status')
    op.drop_column('assignment_submissions', 'ocr_confidence')
    op.drop_column('assignment_submissions', 'ocr_text')
    
    # Drop writer_verification_results table
    op.drop_index('idx_writer_verification_flagged', 'writer_verification_results')
    op.drop_index('idx_writer_verification_submission', 'writer_verification_results')
    op.drop_table('writer_verification_results')
    
    # Drop plagiarism_checks table
    op.drop_index('idx_plagiarism_flagged', 'plagiarism_checks')
    op.drop_index('idx_plagiarism_submission', 'plagiarism_checks')
    op.drop_table('plagiarism_checks')
    
    # Drop handwriting_baseline_samples table
    op.drop_index('idx_baseline_sample_num', 'handwriting_baseline_samples')
    op.drop_index('idx_baseline_student', 'handwriting_baseline_samples')
    op.drop_table('handwriting_baseline_samples')
