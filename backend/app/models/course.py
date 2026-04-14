from sqlalchemy import Column, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.user import User
from .common import CommonModel


class Course(CommonModel):
    __tablename__ = "courses"

    name = Column(String(100), nullable=False)
    instructor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Semester system
    semester = Column(String(20), nullable=True)  # "Spring", "Summer", "Fall"
    year = Column(Integer, nullable=True)
    
    # Schedule
    room_number = Column(String(50), nullable=True)
    schedule_days = Column(String(100), nullable=True)  # JSON string e.g. '["Mon","Wed","Fri"]'
    schedule_time = Column(String(50), nullable=True)   # e.g. "09:00-10:30"
    
    # Seats
    max_seats = Column(Integer, default=30)
    
    # Prerequisites (comma-separated course name strings)
    prerequisite_names = Column(Text, nullable=True)  # e.g. "Programming Fundamentals,Data Structures"
    
    # Relationships
    instructor = relationship("User", foreign_keys=[instructor_id])
    registered_students = relationship("RegisteredCourse", back_populates="course")
    assignments = relationship("Assignment", back_populates="course", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="course", cascade="all, delete-orphan")

    def __repr__(self):
        return f"Course(name={self.name}, instructor_id={self.instructor_id}, semester={self.semester}, year={self.year})"


metadata = Base.metadata
