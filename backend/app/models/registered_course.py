from sqlalchemy import Column, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.user import User
from .common import ConcreteDataModel, TenantMixin


class RegisteredCourse(TenantMixin, ConcreteDataModel):
    __tablename__ = "registered_courses"

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    course = relationship("Course", back_populates="registered_students")
    
    # Ensure a user can only register for a course once
    __table_args__ = (
        UniqueConstraint('user_id', 'course_id', name='unique_user_course'),
    )

    def __repr__(self):
        return f"RegisteredCourse(user_id={self.user_id}, course_id={self.course_id})"


metadata = Base.metadata
