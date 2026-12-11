from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.quiz import (
    Quiz as QuizModel,
    QuizQuestion as QuizQuestionModel,
    QuizOption as QuizOptionModel,
    QuizSubmission as QuizSubmissionModel,
    QuizSubmissionAnswer as QuizSubmissionAnswerModel
)
from app.models.course import Course as CourseModel
from app.models.user import User as UserModel
from app.schemas.quiz import (
    QuizCreate, QuizUpdate, QuizSubmissionCreate, QuizSubmissionGrade
)
from app.utils.constant.globals import UserRole


async def get_quiz_by_id(db: Session, quiz_id: int):
    """Get a quiz by its ID"""
    db_quiz = db.query(QuizModel).filter(QuizModel.id == quiz_id).first()
    if db_quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")
    return db_quiz


async def get_quiz_with_details(db: Session, quiz_id: int, include_correct_answers: bool = False):
    """Get a quiz with course, creator, and questions with options"""
    db_quiz = (
        db.query(QuizModel)
        .options(
            joinedload(QuizModel.course).joinedload(CourseModel.instructor),
            joinedload(QuizModel.created_by),
            joinedload(QuizModel.questions).joinedload(QuizQuestionModel.options)
        )
        .filter(QuizModel.id == quiz_id)
        .first()
    )
    if db_quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")
    
    # Add submission counts
    submission_count = db.query(QuizSubmissionModel).filter(
        QuizSubmissionModel.quiz_id == quiz_id
    ).count()
    
    graded_count = db.query(QuizSubmissionModel).filter(
        QuizSubmissionModel.quiz_id == quiz_id,
        QuizSubmissionModel.total_score.isnot(None)
    ).count()
    
    db_quiz.submission_count = submission_count
    db_quiz.graded_count = graded_count
    
    # If not including correct answers, remove them from options
    if not include_correct_answers:
        for question in db_quiz.questions:
            for option in question.options:
                # Detach first: blanking a live ORM object would be autoflushed by the
                # next query as UPDATE ... is_correct = NULL (and fail / wipe the answer key).
                db.expunge(option)
                option.is_correct = None  # Hide correct answer
    
    return db_quiz


def create_quiz(db: Session, quiz: QuizCreate, created_by_id: int):
    """Create a new quiz with questions and options"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == quiz.course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Validate that each question has at least one correct option
    for question in quiz.questions:
        correct_options = [opt for opt in question.options if opt.is_correct]
        if len(correct_options) == 0:
            raise HTTPException(
                status_code=400,
                detail=f"Question '{question.question_text[:50]}...' must have at least one correct option"
            )
        if len(correct_options) > 1:
            raise HTTPException(
                status_code=400,
                detail=f"Question '{question.question_text[:50]}...' can only have one correct option (single-select MCQ)"
            )
        if len(question.options) < 2:
            raise HTTPException(
                status_code=400,
                detail=f"Question '{question.question_text[:50]}...' must have at least 2 options"
            )
    
    # Create quiz
    new_quiz = QuizModel(
        course_id=quiz.course_id,
        created_by_id=created_by_id,
        title=quiz.title,
        description=quiz.description,
        deadline=quiz.deadline,
        lock_after_deadline=quiz.lock_after_deadline,
        total_marks=quiz.total_marks,
        time_limit_minutes=quiz.time_limit_minutes,
        status=quiz.status,
    )
    db.add(new_quiz)
    db.flush()  # Get the quiz ID
    
    # Create questions and options
    for question_idx, question_data in enumerate(quiz.questions):
        new_question = QuizQuestionModel(
            quiz_id=new_quiz.id,
            question_text=question_data.question_text,
            marks=question_data.marks,
            order=question_data.order if question_data.order > 0 else question_idx + 1,
        )
        db.add(new_question)
        db.flush()  # Get the question ID
        
        # Create options
        for option_idx, option_data in enumerate(question_data.options):
            new_option = QuizOptionModel(
                question_id=new_question.id,
                option_text=option_data.option_text,
                is_correct=option_data.is_correct,
                order=option_data.order if option_data.order > 0 else option_idx + 1,
            )
            db.add(new_option)
    
    db.commit()
    db.refresh(new_quiz)
    return new_quiz


def get_quizzes_by_course(db: Session, course_id: int, skip: int, limit: int, include_drafts: bool = False):
    """Get the quizzes of a course (drafts only when ``include_drafts``)"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    query = db.query(QuizModel).options(joinedload(QuizModel.created_by)).filter(QuizModel.course_id == course_id)
    if not include_drafts:
        query = query.filter(QuizModel.status != "draft")
    return (
        query
        .order_by(QuizModel.deadline.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


async def update_quiz(db: Session, quiz_id: int, quiz: QuizUpdate):
    """Update a quiz (only metadata, not questions)"""
    db_quiz = await get_quiz_by_id(db, quiz_id)
    
    updated_data = quiz.model_dump(exclude_unset=True)
    for key, value in updated_data.items():
        setattr(db_quiz, key, value)
    
    db.add(db_quiz)
    db.commit()
    db.refresh(db_quiz)
    return db_quiz


async def delete_quiz(db: Session, quiz_id: int):
    """Delete a quiz and all its submissions, questions, and options (hard delete)"""
    db_quiz = await get_quiz_by_id(db, quiz_id)
    
    # Get quiz title before deletion for message
    quiz_title = db_quiz.title
    
    # Delete all submissions (cascade will handle answers, but we explicitly delete to ensure cleanup)
    submissions = db.query(QuizSubmissionModel).filter(
        QuizSubmissionModel.quiz_id == quiz_id
    ).all()
    
    for submission in submissions:
        # Delete all answers for this submission
        db.query(QuizSubmissionAnswerModel).filter(
            QuizSubmissionAnswerModel.submission_id == submission.id
        ).delete()
        # Delete submission
        db.delete(submission)
    
    # Delete all questions (cascade will handle options)
    questions = db.query(QuizQuestionModel).filter(
        QuizQuestionModel.quiz_id == quiz_id
    ).all()
    
    for question in questions:
        # Delete all options for this question
        db.query(QuizOptionModel).filter(
            QuizOptionModel.question_id == question.id
        ).delete()
        # Delete question
        db.delete(question)
    
    # Delete the quiz
    db.delete(db_quiz)
    db.commit()
    return {"msg": f"Quiz '{quiz_title}' and all its data deleted successfully"}


async def get_quiz_submission_by_id(db: Session, submission_id: int):
    """Get a quiz submission by its ID"""
    db_submission = db.query(QuizSubmissionModel).filter(
        QuizSubmissionModel.id == submission_id
    ).first()
    if db_submission is None:
        raise HTTPException(status_code=404, detail="Quiz submission not found")
    return db_submission


async def get_quiz_submission_with_details(db: Session, submission_id: int):
    """Get a quiz submission with all details"""
    db_submission = (
        db.query(QuizSubmissionModel)
        .options(
            joinedload(QuizSubmissionModel.quiz),
            joinedload(QuizSubmissionModel.student),
            joinedload(QuizSubmissionModel.graded_by),
            joinedload(QuizSubmissionModel.answers).joinedload(QuizSubmissionAnswerModel.question),
            joinedload(QuizSubmissionModel.answers).joinedload(QuizSubmissionAnswerModel.selected_option)
        )
        .filter(QuizSubmissionModel.id == submission_id)
        .first()
    )
    if db_submission is None:
        raise HTTPException(status_code=404, detail="Quiz submission not found")
    return db_submission


async def create_quiz_submission(
    db: Session,
    submission: QuizSubmissionCreate,
    student_id: int
):
    """Create a new quiz submission and auto-grade it"""
    # Verify quiz exists (drafts are invisible to students)
    quiz = await get_quiz_by_id(db, submission.quiz_id)
    if quiz.status == "draft":
        raise HTTPException(status_code=404, detail="Quiz not found")

    # Verify student is enrolled
    from app.api.functions.course import is_enrolled
    if not is_enrolled(db, student_id, quiz.course_id):
        raise HTTPException(status_code=403, detail="You must be enrolled in this course to submit quizzes")


    # Check if quiz is locked
    # Make deadline timezone-aware if it's naive (for SQLite compatibility)
    deadline = quiz.deadline
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)

    if quiz.lock_after_deadline and datetime.now(timezone.utc) > deadline:
        raise HTTPException(
            status_code=400,
            detail="Quiz deadline has passed and submissions are locked"
        )
    
    # Check if student already submitted
    existing_submission = (
        db.query(QuizSubmissionModel)
        .filter(
            QuizSubmissionModel.quiz_id == submission.quiz_id,
            QuizSubmissionModel.student_id == student_id
        )
        .first()
    )
    
    if existing_submission:
        raise HTTPException(
            status_code=400,
            detail="You have already submitted this quiz. Only one submission is allowed."
        )
    
    # Get quiz with questions and options
    quiz_with_details = await get_quiz_with_details(db, submission.quiz_id, include_correct_answers=True)
    
    # Validate all questions are answered
    question_ids = {q.id for q in quiz_with_details.questions}
    answered_question_ids = {ans.question_id for ans in submission.answers}
    
    if question_ids != answered_question_ids:
        missing = question_ids - answered_question_ids
        raise HTTPException(
            status_code=400,
            detail=f"All questions must be answered. Missing answers for questions: {missing}"
        )
    
    # Create submission
    new_submission = QuizSubmissionModel(
        quiz_id=submission.quiz_id,
        student_id=student_id,
        submission_time=datetime.now(timezone.utc),
        time_taken_minutes=submission.time_taken_minutes,
    )
    db.add(new_submission)
    db.flush()  # Get submission ID
    
    # Calculate total score
    total_score = Decimal("0.00")
    
    # Create answers and auto-grade
    for answer_data in submission.answers:
        # Verify question and option exist
        question = next((q for q in quiz_with_details.questions if q.id == answer_data.question_id), None)
        if question is None:
            raise HTTPException(status_code=404, detail=f"Question {answer_data.question_id} not found")
        
        option = next((opt for opt in question.options if opt.id == answer_data.selected_option_id), None)
        if option is None:
            raise HTTPException(status_code=404, detail=f"Option {answer_data.selected_option_id} not found")
        
        # Check if answer is correct
        is_correct = option.is_correct
        marks_earned = question.marks if is_correct else Decimal("0.00")
        total_score += marks_earned
        
        # Create answer record
        new_answer = QuizSubmissionAnswerModel(
            submission_id=new_submission.id,
            question_id=answer_data.question_id,
            selected_option_id=answer_data.selected_option_id,
            is_correct=is_correct,
            marks_earned=marks_earned,
        )
        db.add(new_answer)
    
    # Set total score
    new_submission.total_score = total_score
    new_submission.graded_at = datetime.now(timezone.utc)
    
    db.commit()
    db.refresh(new_submission)
    return new_submission


def get_submissions_by_quiz(db: Session, quiz_id: int, skip: int, limit: int):
    """Get all submissions for a specific quiz"""
    # Verify quiz exists
    quiz = db.query(QuizModel).filter(QuizModel.id == quiz_id).first()
    if quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")
    
    return (
        db.query(QuizSubmissionModel)
        .options(
            joinedload(QuizSubmissionModel.student),
            joinedload(QuizSubmissionModel.graded_by)
        )
        .filter(
            QuizSubmissionModel.quiz_id == quiz_id
        )
        .order_by(QuizSubmissionModel.submission_time.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_submissions_by_student(db: Session, student_id: int, skip: int, limit: int):
    """Get all quiz submissions by a specific student"""
    return (
        db.query(QuizSubmissionModel)
        .options(
            joinedload(QuizSubmissionModel.quiz).joinedload(QuizModel.course)
        )
        .filter(
            QuizSubmissionModel.student_id == student_id
        )
        .order_by(QuizSubmissionModel.submission_time.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


async def grade_quiz_submission(
    db: Session,
    submission_id: int,
    grade_data: QuizSubmissionGrade,
    graded_by_id: int
):
    """Manually grade or update grade for a quiz submission"""
    db_submission = await get_quiz_submission_by_id(db, submission_id)
    
    # Verify quiz exists and get total marks
    quiz = await get_quiz_by_id(db, db_submission.quiz_id)
    
    # Validate grade doesn't exceed total marks
    if grade_data.total_score > quiz.total_marks:
        raise HTTPException(
            status_code=400,
            detail=f"Score cannot exceed total marks ({quiz.total_marks})"
        )
    
    db_submission.total_score = grade_data.total_score
    db_submission.feedback = grade_data.feedback
    db_submission.graded_by_id = graded_by_id
    db_submission.graded_at = datetime.now(timezone.utc)
    
    db.add(db_submission)
    db.commit()
    db.refresh(db_submission)
    return db_submission


async def get_student_submission_for_quiz(
    db: Session,
    quiz_id: int,
    student_id: int
):
    """Get a student's submission for a specific quiz"""
    submission = (
        db.query(QuizSubmissionModel)
        .options(
            joinedload(QuizSubmissionModel.quiz),
            joinedload(QuizSubmissionModel.answers).joinedload(QuizSubmissionAnswerModel.question),
            joinedload(QuizSubmissionModel.answers).joinedload(QuizSubmissionAnswerModel.selected_option)
        )
        .filter(
            QuizSubmissionModel.quiz_id == quiz_id,
            QuizSubmissionModel.student_id == student_id
        )
        .first()
    )
    return submission

