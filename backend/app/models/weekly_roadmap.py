from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from .common import ConcreteDataModel, TenantMixin


class WeeklyRoadmap(TenantMixin, ConcreteDataModel):
    __tablename__ = "weekly_roadmaps"

    course_id    = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    week_number  = Column(Integer, nullable=False)          # 1-based
    topic        = Column(String(255), nullable=False)      # Main topic title
    objectives   = Column(Text, nullable=True)              # Bullet points / detail
    notes        = Column(Text, nullable=True)              # Assessment info, labs, etc.
    is_completed = Column(Boolean, default=False)

    course = relationship("Course", foreign_keys=[course_id])

    def __repr__(self):
        return f"WeeklyRoadmap(course={self.course_id}, week={self.week_number}, topic={self.topic!r})"
