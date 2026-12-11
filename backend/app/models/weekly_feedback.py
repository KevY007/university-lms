from sqlalchemy import Boolean, Column, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from .common import ConcreteDataModel, TenantMixin


class WeeklyCourseFeedback(TenantMixin, ConcreteDataModel):
    """
    One feedback entry per student per course per week.
    week_start is the Monday (ISO date) of the class week.
    student_id stored internally for duplicate prevention but NEVER exposed to teachers.
    """
    __tablename__ = "weekly_course_feedbacks"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", "week_start", name="uq_weekly_feedback_once"),
    )

    student_id   = Column(Integer, ForeignKey("users.id",    ondelete="SET NULL"), nullable=True,  index=True)
    course_id    = Column(Integer, ForeignKey("courses.id",  ondelete="CASCADE"),  nullable=False, index=True)
    week_start   = Column(Date,    nullable=False, index=True)  # Monday of the week

    # Teaching-improvement ratings (1–5)
    rating_overall    = Column(Float, nullable=False)
    rating_clarity    = Column(Float, nullable=False)   # how clearly topics explained
    rating_engagement = Column(Float, nullable=False)   # interactivity / student involvement
    rating_pace       = Column(Float, nullable=False)   # speed of delivery

    # Categorical
    difficulty_level  = Column(String(20), nullable=True)   # too_easy | just_right | too_hard

    # Optional text (anonymous)
    feedback_text     = Column(Text, nullable=True)

    # AI-enriched
    sentiment_score   = Column(Float, nullable=True)
