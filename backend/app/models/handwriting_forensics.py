"""
Database models for handwriting forensics system
"""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Boolean, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from app.models.common import ConcreteDataModel, TenantMixin


class HandwritingBaselineSample(TenantMixin, ConcreteDataModel):
    """
    Student handwriting baseline samples for writer verification
    Students upload 3-5 baseline samples during enrollment
    """
    __tablename__ = "handwriting_baseline_samples"

    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    sample_number = Column(Integer, nullable=False)  # 1-5
    upload_id = Column(Integer, ForeignKey("course_uploads.id", ondelete="CASCADE"), nullable=True)  # Nullable: new system saves files directly
    quality_score = Column(Numeric(5, 2), nullable=True)  # 0-100
    preprocessing_status = Column(String(50), nullable=False, default='pending')  # pending/processing/completed/failed
    image_dimensions = Column(String(50), nullable=True)  # "2480x3508"
    dpi = Column(Integer, nullable=True)
    embedding_vector_json = Column(Text, nullable=True)  # JSON array of feature vector
    is_approved = Column(Boolean, nullable=False, default=False)
    rejection_reason = Column(Text, nullable=True)
    
    # Relationships
    student = relationship("User", foreign_keys=[student_id])
    upload = relationship("CourseUpload", foreign_keys=[upload_id])

    def __repr__(self):
        return f"HandwritingBaselineSample(id={self.id}, student_id={self.student_id}, sample_number={self.sample_number})"


class WriterVerificationResult(TenantMixin, ConcreteDataModel):
    """
    Writer authentication results
    Compares submission handwriting against student's baseline samples
    """
    __tablename__ = "writer_verification_results"

    submission_id = Column(Integer, ForeignKey("assignment_submissions.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    similarity_score = Column(Numeric(5, 4), nullable=False)  # 0-1 (Siamese network output)
    confidence_level = Column(String(50), nullable=False)  # 'verified', 'review_needed', 'flagged'
    baseline_comparison_count = Column(Integer, nullable=False, default=3)
    flagged = Column(Boolean, nullable=False, default=False)
    
    # Relationships
    submission = relationship("AssignmentSubmission", foreign_keys=[submission_id])
    student = relationship("User", foreign_keys=[student_id])

    def __repr__(self):
        return f"WriterVerificationResult(id={self.id}, submission_id={self.submission_id}, confidence={self.confidence_level})"


class ForensicsSettings(TenantMixin, ConcreteDataModel):
    """
    Configurable settings for forensic analysis: one row PER institution, created lazily.
    Allows admins to adjust thresholds and features dynamically
    """
    __tablename__ = "forensics_settings"
    __table_args__ = (UniqueConstraint("institution_id", name="uq_forensics_settings_institution"),)

    # Plagiarism thresholds
    plagiarism_threshold = Column(Numeric(4, 2), nullable=False, default=0.85)  # ≥85% = flagged
    
    # Writer verification thresholds
    writer_verification_threshold = Column(Numeric(4, 2), nullable=False, default=0.60)  # ≥60% = verified
    writer_flag_threshold = Column(Numeric(4, 2), nullable=False, default=0.35)  # <35% = flagged
    
    # Feature flags
    auto_analyze_on_submission = Column(Boolean, nullable=False, default=True)
    require_baseline_samples = Column(Boolean, nullable=False, default=True)
    min_baseline_samples = Column(Integer, nullable=False, default=3)
    
    # Audit fields
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Relationship
    updater = relationship("User", foreign_keys=[updated_by])

    def __repr__(self):
        return f"ForensicsSettings(id={self.id}, plagiarism_threshold={self.plagiarism_threshold}, writer_threshold={self.writer_verification_threshold})"
