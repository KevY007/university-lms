from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .common import ConcreteDataModel, TenantMixin


class TeacherReview(TenantMixin, ConcreteDataModel):
    __tablename__ = "teacher_reviews"
    __table_args__ = (
        UniqueConstraint("reviewer_id", "course_id", "semester", "year", name="uq_review_once_per_course_sem"),
    )

    teacher_id   = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id    = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id  = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    semester     = Column(String(20), nullable=False)   # Spring / Summer / Fall
    year         = Column(Integer,    nullable=False)

    # ── Ratings 1.0–5.0 ──────────────────────────────────────────────────────
    rating_overall       = Column(Float, nullable=False)
    rating_clarity       = Column(Float, nullable=False)
    rating_knowledge     = Column(Float, nullable=False)
    rating_engagement    = Column(Float, nullable=False)
    rating_support       = Column(Float, nullable=False)
    rating_communication = Column(Float, nullable=False)
    rating_practical     = Column(Float, nullable=False)

    review_text          = Column(Text,  nullable=True)

    # ── AI / Moderation ───────────────────────────────────────────────────────
    sentiment_score      = Column(Float,   nullable=True)   # -1.0 to 1.0
    ai_anomaly_score     = Column(Float,   nullable=True)   # 0.0–1.0  higher = suspicious
    is_spam              = Column(Boolean, default=False, nullable=False)
    is_verified_student  = Column(Boolean, default=False, nullable=False)

    # pending | approved | rejected | flagged
    moderation_status    = Column(String(20), default="pending", nullable=False, index=True)
    admin_notes          = Column(Text, nullable=True)

    sessions_at_review   = Column(Integer, default=0, nullable=False)

    teacher  = relationship("User", foreign_keys=[teacher_id])
    reviewer = relationship("User", foreign_keys=[reviewer_id])

    def __repr__(self):
        return f"TeacherReview(teacher={self.teacher_id}, course={self.course_id}, sem={self.semester}/{self.year})"


class ReviewDispute(TenantMixin, ConcreteDataModel):
    __tablename__ = "review_disputes"

    review_id    = Column(Integer, ForeignKey("teacher_reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id   = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    reason       = Column(Text, nullable=False)
    defense_text = Column(Text, nullable=True)

    # open | under_review | resolved_kept | resolved_removed
    status       = Column(String(30), default="open", nullable=False, index=True)
    admin_notes  = Column(Text, nullable=True)

    resolved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at    = Column(DateTime(timezone=True), nullable=True)

    review   = relationship("TeacherReview", foreign_keys=[review_id])
    teacher  = relationship("User", foreign_keys=[teacher_id])
    resolver = relationship("User", foreign_keys=[resolved_by_id])

    def __repr__(self):
        return f"ReviewDispute(review={self.review_id}, teacher={self.teacher_id}, status={self.status})"
