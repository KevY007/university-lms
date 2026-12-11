from sqlalchemy import Column, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.user import User
from .common import CommonModel, ConcreteDataModel, TenantMixin


class Course(TenantMixin, CommonModel):
    __tablename__ = "courses"

    name = Column(String(100), nullable=False)
    instructor_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Semester system
    semester = Column(String(20), nullable=True)  # "Spring", "Summer", "Fall"
    year = Column(Integer, nullable=True)

    # Schedule — legacy denormalized summary (kept in sync from `schedules` for
    # backward-compatible readers: DB admin panel, audit, any un-migrated client).
    # The per-day `schedules` relationship below is the source of truth.
    room_number = Column(String(50), nullable=True)
    schedule_days = Column(String(100), nullable=True)  # JSON string e.g. '["Mon","Wed","Fri"]'
    schedule_time = Column(String(50), nullable=True)   # e.g. "09:00-10:30"

    # Seats
    max_seats = Column(Integer, default=30)

    # Prerequisites (comma-separated course name strings)
    prerequisite_names = Column(Text, nullable=True)  # e.g. "Programming Fundamentals,Data Structures"
    meeting_url = Column(String(500), nullable=True)  # https link to the online class

    # Relationships
    instructor = relationship("User", foreign_keys=[instructor_id])
    registered_students = relationship("RegisteredCourse", back_populates="course")
    assignments = relationship("Assignment", back_populates="course", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="course", cascade="all, delete-orphan")
    # Per-day schedule: one slot per weekday, each with its own room + time.
    schedules = relationship(
        "CourseSchedule",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="CourseSchedule.id",
    )

    def __repr__(self):
        return f"Course(name={self.name}, instructor_id={self.instructor_id}, semester={self.semester}, year={self.year})"


class CourseSchedule(TenantMixin, ConcreteDataModel):
    """One class session per weekday for a course.

    Each row is a single day's meeting with its own room and time range, so a
    course can meet in different rooms / at different times on different days
    (e.g. Mon R-23 09:00-10:30, Wed R-15 13:00-14:30). One row per (course, day).
    """
    __tablename__ = "course_schedules"
    __table_args__ = (UniqueConstraint("course_id", "day", name="uq_course_schedule_day"),)

    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(String(10), nullable=False)             # "Mon".."Sat"
    # Registry link (preferred). room_number mirrors Room.name so legacy
    # readers and the string-based clash check keep working; free-text rooms
    # from old clients keep room_id NULL.
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True, index=True)
    room_number = Column(String(50), nullable=True)
    schedule_time = Column(String(50), nullable=False)   # "HH:MM-HH:MM"

    course = relationship("Course", back_populates="schedules")
    room = relationship("Room", foreign_keys=[room_id])

    def __repr__(self):
        return f"CourseSchedule(course_id={self.course_id}, day={self.day}, room={self.room_number}, time={self.schedule_time})"


metadata = Base.metadata
