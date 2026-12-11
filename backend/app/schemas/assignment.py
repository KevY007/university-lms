from datetime import datetime
from typing import Literal, Optional
from decimal import Decimal

from pydantic import BaseModel, field_serializer


class AssignmentBase(BaseModel):
    title: str
    description: Optional[str] = None
    deadline: datetime
    lock_after_deadline: bool = True
    total_marks: Decimal = Decimal("2.00")
    assignment_file_id: Optional[int] = None
    requires_handwriting: bool = False
    requires_typed_plagiarism: bool = False
    is_coding_assignment: bool = False
    difficulty: Optional[str] = 'Medium'
    status: Literal["draft", "published"] = "published"


class AssignmentCreate(AssignmentBase):
    course_id: int


class AssignmentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    lock_after_deadline: Optional[bool] = None
    total_marks: Optional[Decimal] = None
    assignment_file_id: Optional[int] = None
    requires_handwriting: Optional[bool] = None
    requires_typed_plagiarism: Optional[bool] = None
    is_coding_assignment: Optional[bool] = None
    difficulty: Optional[str] = None


class Assignment(AssignmentBase):
    id: int
    course_id: int
    created_by_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AssignmentWithDetails(Assignment):
    course: Optional["Course"] = None
    created_by: Optional["User"] = None
    submission_count: Optional[int] = None
    graded_count: Optional[int] = None
    assignment_file: Optional["CourseUpload"] = None

    class Config:
        from_attributes = True


class AssignmentSubmissionBase(BaseModel):
    upload_id: int


class AssignmentSubmissionCreate(AssignmentSubmissionBase):
    assignment_id: int


class AssignmentSubmissionGrade(BaseModel):
    grade: Decimal
    feedback: Optional[str] = None


class AssignmentSubmission(AssignmentSubmissionBase):
    id: int
    assignment_id: int
    student_id: int
    submission_time: datetime
    grade: Optional[Decimal] = None
    graded_by_id: Optional[int] = None
    graded_at: Optional[datetime] = None
    feedback: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    # Forensic analysis status (plagiarism check / handwriting verification)
    ocr_text: Optional[str] = None
    ocr_confidence: Optional[Decimal] = None
    ocr_status: str = 'pending'
    preprocessing_metadata: Optional[str] = None
    forensic_analysis_completed: bool = False
    forensic_analysis_at: Optional[datetime] = None
    forensic_progress: int = 0  # 0-100 percentage

    class Config:
        from_attributes = True

    @field_serializer('ocr_confidence')
    def serialize_ocr_confidence(self, value: Optional[Decimal]) -> Optional[float]:
        """Convert OCR confidence from decimal (0-1) to percentage (0-100) for frontend"""
        if value is None:
            return None
        # Database stores as decimal (0-1), convert to percentage for display
        return float(value * 100)


class AssignmentSubmissionWithDetails(AssignmentSubmission):
    assignment: Optional[Assignment] = None
    student: Optional["User"] = None
    graded_by: Optional["User"] = None
    upload: Optional["CourseUpload"] = None
    
    # Writer verification summary (computed field): "verified", "flagged", "review_needed", "pending" or None
    writer_verification_status: Optional[str] = None
    # Quick-overview scores (computed fields)
    writer_similarity_score: Optional[float] = None   # 0-100 percentage
    plagiarism_score: Optional[float] = None          # 0-100 percentage (highest match found)

    class Config:
        from_attributes = True


# Forward references
from app.schemas.course import Course
from app.schemas.user import User
from app.schemas.course_upload import CourseUpload

AssignmentWithDetails.model_rebuild()
AssignmentSubmissionWithDetails.model_rebuild()

