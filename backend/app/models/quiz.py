from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Boolean, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.course import Course
from app.models.user import User
from .common import ConcreteDataModel, TenantMixin


class Quiz(TenantMixin, ConcreteDataModel):
    __tablename__ = "quizzes"

    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    deadline = Column(DateTime(timezone=True), nullable=False)
    lock_after_deadline = Column(Boolean, default=True, nullable=False)
    total_marks = Column(Numeric(10, 2), nullable=False, default=2.00)
    time_limit_minutes = Column(Integer, nullable=True)  # Optional time limit in minutes
    difficulty = Column(String(20), nullable=True, default='Medium')  # Easy, Medium, Hard
    # 'draft' (AI-generated, awaiting teacher approval; hidden from students) or 'published'
    status = Column(String(20), nullable=False, default='published', server_default='published')

    # Relationships
    course = relationship("Course", foreign_keys=[course_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    questions = relationship("QuizQuestion", back_populates="quiz", cascade="all, delete-orphan", order_by="QuizQuestion.order")
    submissions = relationship("QuizSubmission", back_populates="quiz", cascade="all, delete-orphan")

    def __repr__(self):
        return f"Quiz(id={self.id}, course_id={self.course_id}, title={self.title})"


class QuizQuestion(TenantMixin, ConcreteDataModel):
    __tablename__ = "quiz_questions"

    quiz_id = Column(Integer, ForeignKey("quizzes.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    marks = Column(Numeric(10, 2), nullable=False, default=1.00)
    order = Column(Integer, nullable=False, default=0)
    
    # Relationships
    quiz = relationship("Quiz", foreign_keys=[quiz_id], back_populates="questions")
    options = relationship("QuizOption", back_populates="question", cascade="all, delete-orphan", order_by="QuizOption.order")
    submission_answers = relationship("QuizSubmissionAnswer", back_populates="question", cascade="all, delete-orphan")

    def __repr__(self):
        return f"QuizQuestion(id={self.id}, quiz_id={self.quiz_id}, order={self.order})"


class QuizOption(TenantMixin, ConcreteDataModel):
    __tablename__ = "quiz_options"

    question_id = Column(Integer, ForeignKey("quiz_questions.id"), nullable=False)
    option_text = Column(Text, nullable=False)
    is_correct = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    order = Column(Integer, nullable=False, default=0)
    
    # Relationships
    question = relationship("QuizQuestion", foreign_keys=[question_id], back_populates="options")
    submission_answers = relationship("QuizSubmissionAnswer", back_populates="selected_option")

    def __repr__(self):
        return f"QuizOption(id={self.id}, question_id={self.question_id}, is_correct={self.is_correct})"


class QuizSubmission(TenantMixin, ConcreteDataModel):
    __tablename__ = "quiz_submissions"

    quiz_id = Column(Integer, ForeignKey("quizzes.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    submission_time = Column(DateTime(timezone=True), nullable=False)
    total_score = Column(Numeric(10, 2), nullable=True)  # Auto-calculated or manually graded
    graded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    graded_at = Column(DateTime(timezone=True), nullable=True)
    feedback = Column(Text, nullable=True)
    time_taken_minutes = Column(Integer, nullable=True)  # Time taken to complete quiz
    
    # Ensure a student can only submit once per quiz
    __table_args__ = (
        UniqueConstraint('quiz_id', 'student_id', name='unique_quiz_student_submission'),
    )
    
    # Relationships
    quiz = relationship("Quiz", foreign_keys=[quiz_id], back_populates="submissions")
    student = relationship("User", foreign_keys=[student_id])
    graded_by = relationship("User", foreign_keys=[graded_by_id])
    answers = relationship("QuizSubmissionAnswer", back_populates="submission", cascade="all, delete-orphan")

    def __repr__(self):
        return f"QuizSubmission(id={self.id}, quiz_id={self.quiz_id}, student_id={self.student_id})"


class QuizSubmissionAnswer(TenantMixin, ConcreteDataModel):
    __tablename__ = "quiz_submission_answers"

    submission_id = Column(Integer, ForeignKey("quiz_submissions.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("quiz_questions.id"), nullable=False)
    selected_option_id = Column(Integer, ForeignKey("quiz_options.id"), nullable=False)
    is_correct = Column(Boolean, nullable=True)  # Calculated when submission is made
    marks_earned = Column(Numeric(10, 2), nullable=True)  # Marks earned for this answer
    
    # Relationships
    submission = relationship("QuizSubmission", foreign_keys=[submission_id], back_populates="answers")
    question = relationship("QuizQuestion", foreign_keys=[question_id], back_populates="submission_answers")
    selected_option = relationship("QuizOption", foreign_keys=[selected_option_id], back_populates="submission_answers")

    def __repr__(self):
        return f"QuizSubmissionAnswer(id={self.id}, submission_id={self.submission_id}, question_id={self.question_id})"


metadata = Base.metadata

