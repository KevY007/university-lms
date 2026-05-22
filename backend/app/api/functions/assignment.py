from datetime import datetime, timezone
from decimal import Decimal
import logging

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.assignment import Assignment as AssignmentModel, AssignmentSubmission as AssignmentSubmissionModel
from app.models.course import Course as CourseModel
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.models.user import User as UserModel
from app.schemas.assignment import (
    AssignmentCreate, AssignmentUpdate, AssignmentSubmissionCreate, AssignmentSubmissionGrade
)
from app.utils.constant.globals import UserRole
from app.api.functions import forensic_analyzer

logger = logging.getLogger(__name__)


async def get_assignment_by_id(db: Session, assignment_id: int):
    """Get an assignment by its ID"""
    db_assignment = db.query(AssignmentModel).filter(AssignmentModel.id == assignment_id).first()
    if db_assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return db_assignment


async def get_assignment_with_details(db: Session, assignment_id: int):
    """Get an assignment with course and creator details"""
    db_assignment = (
        db.query(AssignmentModel)
        .options(
            joinedload(AssignmentModel.course).joinedload(CourseModel.instructor),
            joinedload(AssignmentModel.created_by),
            joinedload(AssignmentModel.assignment_file).joinedload(CourseUploadModel.uploader)
        )
        .filter(AssignmentModel.id == assignment_id)
        .first()
    )
    if db_assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Add submission counts
    submission_count = db.query(AssignmentSubmissionModel).filter(
        AssignmentSubmissionModel.assignment_id == assignment_id
    ).count()
    
    graded_count = db.query(AssignmentSubmissionModel).filter(
        AssignmentSubmissionModel.assignment_id == assignment_id,
        AssignmentSubmissionModel.grade.isnot(None)
    ).count()
    
    # Add counts as attributes
    db_assignment.submission_count = submission_count
    db_assignment.graded_count = graded_count
    
    return db_assignment


def create_assignment(db: Session, assignment: AssignmentCreate, created_by_id: int):
    """Create a new assignment"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == assignment.course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Verify assignment file exists if provided
    if assignment.assignment_file_id is not None:
        upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == assignment.assignment_file_id).first()
        if upload is None:
            raise HTTPException(status_code=404, detail="Assignment file not found")
    
    new_assignment = AssignmentModel(
        course_id=assignment.course_id,
        created_by_id=created_by_id,
        title=assignment.title,
        description=assignment.description,
        deadline=assignment.deadline,
        lock_after_deadline=assignment.lock_after_deadline,
        total_marks=assignment.total_marks,
        assignment_file_id=assignment.assignment_file_id,
        requires_handwriting=assignment.requires_handwriting,
        requires_typed_plagiarism=assignment.requires_typed_plagiarism,
    )
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)
    return new_assignment


def get_assignments_by_course(db: Session, course_id: int, skip: int, limit: int):
    """Get all assignments for a specific course"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    return (
        db.query(AssignmentModel)
        .options(
            joinedload(AssignmentModel.created_by)
        )
        .filter(AssignmentModel.course_id == course_id)
        .order_by(AssignmentModel.deadline.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


async def update_assignment(db: Session, assignment_id: int, assignment: AssignmentUpdate):
    """Update an assignment"""
    db_assignment = await get_assignment_by_id(db, assignment_id)
    
    updated_data = assignment.model_dump(exclude_unset=True)
    for key, value in updated_data.items():
        setattr(db_assignment, key, value)
    
    db.add(db_assignment)
    db.commit()
    db.refresh(db_assignment)
    return db_assignment


async def delete_assignment(db: Session, assignment_id: int):
    """Delete an assignment and all its submissions (hard delete)"""
    db_assignment = await get_assignment_by_id(db, assignment_id)
    
    # Delete all submissions (cascade will handle this, but we can also explicitly delete)
    submissions = db.query(AssignmentSubmissionModel).filter(
        AssignmentSubmissionModel.assignment_id == assignment_id
    ).all()
    
    for submission in submissions:
        # Delete the associated upload file if it exists
        if submission.upload_id:
            upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == submission.upload_id).first()
            if upload:
                # Delete file from disk
                from pathlib import Path
                if upload.location:
                    file_path = Path(upload.location)
                    if file_path.exists():
                        try:
                            file_path.unlink()
                        except Exception as e:
                            print(f"Failed to delete file {upload.location}: {e}")
                # Delete upload record
                db.delete(upload)
        # Delete submission
        db.delete(submission)
    
    # Delete the assignment
    db.delete(db_assignment)
    db.commit()
    return {"msg": f"Assignment '{db_assignment.title}' and all its submissions deleted successfully"}


async def get_assignment_submission_by_id(db: Session, submission_id: int):
    """Get an assignment submission by its ID"""
    db_submission = db.query(AssignmentSubmissionModel).filter(
        AssignmentSubmissionModel.id == submission_id
    ).first()
    if db_submission is None:
        raise HTTPException(status_code=404, detail="Assignment submission not found")
    return db_submission


async def get_assignment_submission_with_details(db: Session, submission_id: int):
    """Get an assignment submission with all details including writer verification status"""
    from app.models.handwriting_forensics import WriterVerificationResult
    
    db_submission = (
        db.query(AssignmentSubmissionModel)
        .options(
            joinedload(AssignmentSubmissionModel.assignment),
            joinedload(AssignmentSubmissionModel.student),
            joinedload(AssignmentSubmissionModel.graded_by),
            joinedload(AssignmentSubmissionModel.upload)
        )
        .filter(AssignmentSubmissionModel.id == submission_id)
        .first()
    )
    if db_submission is None:
        raise HTTPException(status_code=404, detail="Assignment submission not found")
    
    # Get writer verification status if forensic analysis completed
    writer_status = None
    writer_score = None
    if db_submission.forensic_analysis_completed:
        verification = db.query(WriterVerificationResult).filter(
            WriterVerificationResult.submission_id == submission_id
        ).first()
        
        if verification:
            # Map confidence level to status for display
            if verification.flagged:
                writer_status = "flagged"
            elif verification.confidence_level == "verified":
                writer_status = "verified"
            elif verification.confidence_level in ["review_needed", "uncertain"]:
                writer_status = "review_needed"
            else:
                writer_status = verification.confidence_level
            writer_score = float(verification.similarity_score) * 100
        else:
            # Forensic analysis completed but no writer verification exists
            # This can happen if writer verification failed/errored
            writer_status = "pending"
    
    # Plagiarism: highest similarity score across all checks for this submission
    from sqlalchemy import func as sqlfunc
    from app.models.handwriting_forensics import PlagiarismCheck
    top_plagiarism = db.query(
        sqlfunc.max(PlagiarismCheck.similarity_score)
    ).filter(
        PlagiarismCheck.submission_id == submission_id
    ).scalar()

    # Set the computed fields on the ORM object
    # These will be picked up by Pydantic serialization
    db_submission.writer_verification_status = writer_status
    db_submission.writer_similarity_score = writer_score
    db_submission.plagiarism_score = float(top_plagiarism) if top_plagiarism is not None else None
    
    return db_submission


async def create_assignment_submission(
    db: Session, 
    submission: AssignmentSubmissionCreate, 
    student_id: int
):
    """Create a new assignment submission"""
    # Verify assignment exists
    assignment = await get_assignment_by_id(db, submission.assignment_id)
    
    # Verify student is enrolled
    from app.api.functions.course import is_enrolled
    if not is_enrolled(db, student_id, assignment.course_id):
        raise HTTPException(status_code=403, detail="You must be enrolled in this course to submit assignments")
    
    # Check if assignment is locked
    deadline = assignment.deadline
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    if assignment.lock_after_deadline and datetime.now(timezone.utc) > deadline:
        raise HTTPException(
            status_code=400, 
            detail="Assignment deadline has passed and submissions are locked"
        )
    
    # Verify upload exists
    upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == submission.upload_id).first()
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found")
    
    # Check if student already submitted (allow resubmission by updating existing)
    existing_submission = (
        db.query(AssignmentSubmissionModel)
        .filter(
            AssignmentSubmissionModel.assignment_id == submission.assignment_id,
            AssignmentSubmissionModel.student_id == student_id
        )
        .first()
    )
    
    if existing_submission:
        # Update existing submission
        existing_submission.upload_id = submission.upload_id
        existing_submission.submission_time = datetime.now(timezone.utc)
        # Reset grade if resubmitting
        existing_submission.grade = None
        existing_submission.graded_by_id = None
        existing_submission.graded_at = None
        existing_submission.feedback = None
        db.add(existing_submission)
        db.commit()
        db.refresh(existing_submission)
        
        # Trigger forensic analysis if required
        if assignment.requires_handwriting:
            logger.info(f"Triggering forensic analysis for resubmission {existing_submission.id}")
            try:
                await forensic_analyzer.run_forensic_analysis(existing_submission.id, db)
            except Exception as e:
                logger.error(f"Forensic analysis failed: {str(e)}")
                # Don't fail the submission if forensic analysis fails
        
        return existing_submission
    
    # Create new submission
    new_submission = AssignmentSubmissionModel(
        assignment_id=submission.assignment_id,
        student_id=student_id,
        upload_id=submission.upload_id,
        submission_time=datetime.now(timezone.utc),
    )
    db.add(new_submission)
    db.commit()
    db.refresh(new_submission)

    # Trigger forensic analysis if assignment requires handwriting
    # NOTE: Forensic analysis runs asynchronously via background task
    # The submission is returned immediately, analysis continues in background
    if assignment.requires_handwriting:
        logger.info(f"Queuing forensic analysis for submission {new_submission.id} (will run in background)")
        # Analysis will be triggered by the endpoint using background_tasks
        # This allows the submission to complete quickly without waiting for OCR/forensics

    return new_submission


def get_submissions_by_assignment(db: Session, assignment_id: int, skip: int, limit: int):
    """Get all submissions for a specific assignment"""
    # Verify assignment exists
    assignment = db.query(AssignmentModel).filter(AssignmentModel.id == assignment_id).first()
    if assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    submissions = (
        db.query(AssignmentSubmissionModel)
        .options(
            joinedload(AssignmentSubmissionModel.student),
            joinedload(AssignmentSubmissionModel.upload),
            joinedload(AssignmentSubmissionModel.graded_by)
        )
        .filter(
            AssignmentSubmissionModel.assignment_id == assignment_id
        )
        .order_by(AssignmentSubmissionModel.submission_time.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Attach forensic quick-overview scores to each submission
    from app.models.handwriting_forensics import WriterVerificationResult, PlagiarismCheck
    from sqlalchemy import func as sqlfunc

    for sub in submissions:
        # Writer verification status + similarity score
        writer_status = None
        writer_score = None
        if sub.forensic_analysis_completed:
            verification = db.query(WriterVerificationResult).filter(
                WriterVerificationResult.submission_id == sub.id
            ).first()
            if verification:
                if verification.flagged:
                    writer_status = "flagged"
                elif verification.confidence_level == "verified":
                    writer_status = "verified"
                elif verification.confidence_level in ["review_needed", "uncertain"]:
                    writer_status = "review_needed"
                else:
                    writer_status = verification.confidence_level
                # Convert 0-1 score to 0-100 percentage
                writer_score = float(verification.similarity_score) * 100
            else:
                writer_status = "pending"

        sub.writer_verification_status = writer_status
        sub.writer_similarity_score = writer_score

        # Plagiarism: highest similarity score across all checks for this submission
        top_plagiarism = db.query(
            sqlfunc.max(PlagiarismCheck.similarity_score)
        ).filter(
            PlagiarismCheck.submission_id == sub.id
        ).scalar()
        sub.plagiarism_score = float(top_plagiarism) if top_plagiarism is not None else None

    return submissions


def get_submissions_by_student(db: Session, student_id: int, skip: int, limit: int):
    """Get all submissions by a specific student"""
    return (
        db.query(AssignmentSubmissionModel)
        .options(
            joinedload(AssignmentSubmissionModel.assignment).joinedload(AssignmentModel.course),
            joinedload(AssignmentSubmissionModel.upload)
        )
        .filter(
            AssignmentSubmissionModel.student_id == student_id
        )
        .order_by(AssignmentSubmissionModel.submission_time.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


async def grade_assignment_submission(
    db: Session,
    submission_id: int,
    grade_data: AssignmentSubmissionGrade,
    graded_by_id: int
):
    """Grade an assignment submission"""
    db_submission = await get_assignment_submission_by_id(db, submission_id)
    
    # Verify assignment exists and get total marks
    assignment = await get_assignment_by_id(db, db_submission.assignment_id)
    
    # Validate grade doesn't exceed total marks
    if grade_data.grade > assignment.total_marks:
        raise HTTPException(
            status_code=400,
            detail=f"Grade cannot exceed total marks ({assignment.total_marks})"
        )
    
    db_submission.grade = grade_data.grade
    db_submission.feedback = grade_data.feedback
    db_submission.graded_by_id = graded_by_id
    db_submission.graded_at = datetime.now(timezone.utc)
    
    db.add(db_submission)
    db.commit()
    db.refresh(db_submission)
    return db_submission


async def get_student_submission_for_assignment(
    db: Session,
    assignment_id: int,
    student_id: int
):
    """Get a student's submission for a specific assignment"""
    submission = (
        db.query(AssignmentSubmissionModel)
        .options(
            joinedload(AssignmentSubmissionModel.assignment),
            joinedload(AssignmentSubmissionModel.upload),
            joinedload(AssignmentSubmissionModel.graded_by)
        )
        .filter(
            AssignmentSubmissionModel.assignment_id == assignment_id,
            AssignmentSubmissionModel.student_id == student_id
        )
        .first()
    )
    return submission


async def delete_assignment_submission(db: Session, submission_id: int):
    """Delete an assignment submission and cancel any running forensic analysis"""
    from app.utils.task_manager import task_manager

    db_submission = await get_assignment_submission_by_id(db, submission_id)

    # Cancel any running forensic analysis for this submission
    if task_manager.is_cancelled(submission_id) or submission_id in task_manager.running_tasks:
        task_manager.cancel_task(submission_id)
        logger.info(f"[DELETE] ⛔ Cancelled forensic analysis for submission {submission_id}")

    # Delete submission (forensics tables have CASCADE delete, so they'll be auto-deleted)
    db.delete(db_submission)
    db.commit()

    logger.info(f"[DELETE] ✓ Deleted submission {submission_id} and related forensic data")
    return {"message": "Submission deleted successfully"}

