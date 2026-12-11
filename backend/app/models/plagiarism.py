"""Database model for typed-document plagiarism results."""

from sqlalchemy import Boolean, Column, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.models.common import ConcreteDataModel, TenantMixin


class PlagiarismCheck(TenantMixin, ConcreteDataModel):
    """
    Plagiarism detection result for one assignment submission.
    Each row is the comparison of the submission against one other submission.
    """
    __tablename__ = "plagiarism_checks"

    submission_id = Column(Integer, ForeignKey("assignment_submissions.id", ondelete="CASCADE"), nullable=False)
    check_type = Column(String(50), nullable=False)  # 'tfidf'
    similarity_score = Column(Numeric(5, 2), nullable=False)  # 0-100
    matched_submission_ids = Column(Text, nullable=True)  # JSON array of matched submission IDs
    matched_snippets = Column(Text, nullable=True)  # JSON array of matched text snippets
    flagged = Column(Boolean, nullable=False, default=False)

    # Relationships
    submission = relationship("AssignmentSubmission", foreign_keys=[submission_id])

    def __repr__(self):
        return f"PlagiarismCheck(id={self.id}, submission_id={self.submission_id}, score={self.similarity_score})"
