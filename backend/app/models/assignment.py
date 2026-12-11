from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Boolean, Numeric, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.course import Course
from app.models.user import User
from .common import ConcreteDataModel, TenantMixin


class Assignment(TenantMixin, ConcreteDataModel):
    __tablename__ = "assignments"

    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    deadline = Column(DateTime(timezone=True), nullable=False)
    lock_after_deadline = Column(Boolean, default=True, nullable=False)
    total_marks = Column(Numeric(10, 2), nullable=False, default=2.00)
    assignment_file_id = Column(Integer, ForeignKey("course_uploads.id"), nullable=True)
    requires_handwriting = Column(Boolean, default=False, nullable=False, server_default='false')
    requires_typed_plagiarism = Column(Boolean, default=False, nullable=False)
    is_coding_assignment = Column(Boolean, default=False, nullable=False)
    difficulty = Column(String(20), nullable=True, default='Medium')  # Easy, Medium, Hard
    # 'draft' (AI-generated, awaiting teacher approval; hidden from students) or 'published'
    status = Column(String(20), nullable=False, default='published', server_default='published')

    # Relationships
    course = relationship("Course", foreign_keys=[course_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    submissions = relationship("AssignmentSubmission", back_populates="assignment", cascade="all, delete-orphan")
    assignment_file = relationship("CourseUpload", foreign_keys=[assignment_file_id])

    def __repr__(self):
        return f"Assignment(id={self.id}, course_id={self.course_id}, title={self.title})"


class AssignmentSubmission(TenantMixin, ConcreteDataModel):
    __tablename__ = "assignment_submissions"

    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    upload_id = Column(Integer, ForeignKey("course_uploads.id"), nullable=False)
    submission_time = Column(DateTime(timezone=True), nullable=False)
    grade = Column(Numeric(10, 2), nullable=True)
    graded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    graded_at = Column(DateTime(timezone=True), nullable=True)
    feedback = Column(Text, nullable=True)
    
    # Forensic analysis status: typed-document plagiarism and handwriting verification (OCR + progress)
    ocr_text = Column(Text, nullable=True)
    ocr_confidence = Column(Numeric(5, 4), nullable=True)
    ocr_status = Column(String(50), nullable=False, default='pending')
    forensic_progress = Column(Integer, nullable=False, default=0)  # 0-100 percentage
    preprocessing_metadata = Column(Text, nullable=True)
    forensic_analysis_completed = Column(Boolean, nullable=False, default=False)
    forensic_analysis_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    assignment = relationship("Assignment", foreign_keys=[assignment_id], back_populates="submissions")
    student = relationship("User", foreign_keys=[student_id])
    graded_by = relationship("User", foreign_keys=[graded_by_id])
    upload = relationship("CourseUpload", foreign_keys=[upload_id])

    def __repr__(self):
        return f"AssignmentSubmission(id={self.id}, assignment_id={self.assignment_id}, student_id={self.student_id})"


metadata = Base.metadata

