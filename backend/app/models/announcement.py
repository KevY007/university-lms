"""Course announcements posted by a course's teacher (or an admin)."""

from sqlalchemy import Column, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship

from .common import ConcreteDataModel, TenantMixin


class Announcement(TenantMixin, ConcreteDataModel):
    __tablename__ = "announcements"
    __table_args__ = (Index("idx_announcements_course_created", "course_id", "created_at"),)

    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)

    course = relationship("Course", foreign_keys=[course_id])
    author = relationship("User", foreign_keys=[author_id])

    def __repr__(self):
        return f"Announcement(id={self.id}, course_id={self.course_id}, title={self.title!r})"
