from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.user import User
from .common import CommonModel


class Course(CommonModel):
    __tablename__ = "courses"

    name = Column(String(100), nullable=False)
    instructor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    instructor = relationship("User", foreign_keys=[instructor_id])
    registered_students = relationship("RegisteredCourse", back_populates="course")
    assignments = relationship("Assignment", back_populates="course", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="course", cascade="all, delete-orphan")

    def __repr__(self):
        return f"Course(name={self.name}, instructor_id={self.instructor_id})"


metadata = Base.metadata
