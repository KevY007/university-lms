from datetime import datetime
from typing import Literal, Optional, List
from decimal import Decimal

from pydantic import BaseModel


class QuizOptionBase(BaseModel):
    option_text: str
    is_correct: Optional[bool] = False  # Optional to allow None when hiding for students
    order: int = 0


class QuizOptionCreate(QuizOptionBase):
    pass


class QuizOption(QuizOptionBase):
    id: int
    question_id: int
    is_correct: Optional[bool] = None  # Optional to allow hiding for students
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuizQuestionBase(BaseModel):
    question_text: str
    marks: Decimal = Decimal("1.00")
    order: int = 0


class QuizQuestionCreate(QuizQuestionBase):
    options: List[QuizOptionCreate]


class QuizQuestion(QuizQuestionBase):
    id: int
    quiz_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuizQuestionWithOptions(QuizQuestion):
    options: List[QuizOption] = []

    class Config:
        from_attributes = True


class QuizBase(BaseModel):
    title: str
    description: Optional[str] = None
    deadline: datetime
    lock_after_deadline: bool = True
    total_marks: Decimal = Decimal("2.00")
    time_limit_minutes: Optional[int] = None
    difficulty: Optional[str] = 'Medium'
    status: Literal["draft", "published"] = "published"


class QuizCreate(QuizBase):
    course_id: int
    questions: List[QuizQuestionCreate]


class QuizUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    lock_after_deadline: Optional[bool] = None
    total_marks: Optional[Decimal] = None
    time_limit_minutes: Optional[int] = None
    difficulty: Optional[str] = None


class Quiz(QuizBase):
    id: int
    course_id: int
    created_by_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuizWithDetails(Quiz):
    course: Optional["Course"] = None
    created_by: Optional["User"] = None
    questions: List[QuizQuestionWithOptions] = []
    submission_count: Optional[int] = None
    graded_count: Optional[int] = None

    class Config:
        from_attributes = True


class QuizSubmissionAnswerBase(BaseModel):
    question_id: int
    selected_option_id: int


class QuizSubmissionAnswerCreate(QuizSubmissionAnswerBase):
    pass


class QuizSubmissionAnswer(QuizSubmissionAnswerBase):
    id: int
    submission_id: int
    is_correct: Optional[bool] = None
    marks_earned: Optional[Decimal] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuizSubmissionAnswerWithDetails(QuizSubmissionAnswer):
    question: Optional[QuizQuestion] = None
    selected_option: Optional[QuizOption] = None

    class Config:
        from_attributes = True


class QuizSubmissionBase(BaseModel):
    answers: List[QuizSubmissionAnswerCreate]
    time_taken_minutes: Optional[int] = None


class QuizSubmissionCreate(QuizSubmissionBase):
    quiz_id: int


class QuizSubmissionGrade(BaseModel):
    total_score: Decimal
    feedback: Optional[str] = None


class QuizSubmission(QuizSubmissionBase):
    id: int
    quiz_id: int
    student_id: int
    submission_time: datetime
    total_score: Optional[Decimal] = None
    graded_by_id: Optional[int] = None
    graded_at: Optional[datetime] = None
    feedback: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class QuizSubmissionWithDetails(QuizSubmission):
    quiz: Optional[Quiz] = None
    student: Optional["User"] = None
    graded_by: Optional["User"] = None
    answers: List[QuizSubmissionAnswerWithDetails] = []

    class Config:
        from_attributes = True


# Forward references
from app.schemas.course import Course
from app.schemas.user import User

QuizWithDetails.model_rebuild()
QuizSubmissionWithDetails.model_rebuild()

