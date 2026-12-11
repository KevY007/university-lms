from sqlalchemy import Column, Integer, Float, String, Text, ForeignKey, UniqueConstraint
from .common import ConcreteDataModel, TenantMixin


class LectureFeedback(TenantMixin, ConcreteDataModel):
    __tablename__ = "lecture_feedbacks"
    __table_args__ = (
        UniqueConstraint("student_id", "upload_id", name="uq_one_feedback_per_lecture"),
    )

    upload_id      = Column(Integer, ForeignKey("course_uploads.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id     = Column(Integer, ForeignKey("users.id",          ondelete="SET NULL"), nullable=True,  index=True)
    course_id      = Column(Integer, ForeignKey("courses.id",        ondelete="CASCADE"), nullable=False, index=True)

    # 1-5 ratings
    rating_overall    = Column(Float, nullable=False)
    rating_clarity    = Column(Float, nullable=False)
    rating_pace       = Column(Float, nullable=False)
    rating_usefulness = Column(Float, nullable=False)

    # too_easy | just_right | too_hard
    difficulty_level  = Column(String(20), nullable=True)

    # optional text
    feedback_text     = Column(Text, nullable=True)

    # AI-enriched fields
    sentiment_score   = Column(Float, nullable=True)
