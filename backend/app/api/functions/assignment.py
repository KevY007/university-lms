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
from app.core.storage import get_storage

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


def _tenant_institution_id(db: Session):
    from app.core.tenancy import get_tenant

    tenant = get_tenant(db)
    return tenant if isinstance(tenant, int) and tenant > 0 else None


def ensure_handwriting_allowed(db: Session, institution_id=None) -> None:
    """403 unless the handwriting verification add-on is enabled (used before a TRUE
    ``requires_handwriting`` is stored). Trusted unscoped sessions (scripts) are not gated."""
    from app.core.addons import HANDWRITING_VERIFICATION, ensure_addon

    institution_id = institution_id if institution_id is not None else _tenant_institution_id(db)
    if institution_id is not None:
        ensure_addon(db, institution_id, HANDWRITING_VERIFICATION)


def writer_summary(submission, verification):
    """(status, score 0-100) shown next to a submission, from its latest writer-verification row."""
    if not submission.forensic_analysis_completed:
        return None, None
    if verification is None:
        # Analysis completed but no writer verification exists (it failed / errored)
        return "pending", None
    if verification.flagged:
        status = "flagged"
    elif verification.confidence_level == "verified":
        status = "verified"
    elif verification.confidence_level in ["review_needed", "uncertain"]:
        status = "review_needed"
    else:
        status = verification.confidence_level
    return status, float(verification.similarity_score) * 100


def _latest_verification(db: Session, submission_id: int):
    from app.models.handwriting_forensics import WriterVerificationResult

    return (
        db.query(WriterVerificationResult)
        .filter(WriterVerificationResult.submission_id == submission_id)
        .order_by(WriterVerificationResult.id.desc())
        .first()
    )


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
    
    if assignment.requires_handwriting:
        ensure_handwriting_allowed(db)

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
        is_coding_assignment=assignment.is_coding_assignment,
        difficulty=assignment.difficulty or 'Medium',
        status=assignment.status,
    )
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)
    return new_assignment


def get_assignments_by_course(db: Session, course_id: int, skip: int, limit: int, include_drafts: bool = False):
    """Get the assignments of a course (drafts only when ``include_drafts``)"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    query = (
        db.query(AssignmentModel)
        .options(joinedload(AssignmentModel.created_by))
        .filter(AssignmentModel.course_id == course_id)
    )
    if not include_drafts:
        query = query.filter(AssignmentModel.status != "draft")
    return (
        query
        .order_by(AssignmentModel.deadline.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


async def update_assignment(db: Session, assignment_id: int, assignment: AssignmentUpdate):
    """Update an assignment"""
    db_assignment = await get_assignment_by_id(db, assignment_id)
    
    updated_data = assignment.model_dump(exclude_unset=True)
    if updated_data.get("requires_handwriting"):
        ensure_handwriting_allowed(db, db_assignment.institution_id)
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
    
    storage = get_storage()
    for submission in submissions:
        # Delete the associated upload file if it exists
        if submission.upload_id:
            upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == submission.upload_id).first()
            if upload:
                # Delete file via active storage provider (local or Supabase)
                if upload.location:
                    try:
                        storage.delete(upload.location)
                    except Exception as e:
                        logger.warning(f"Failed to delete file {upload.location}: {e}")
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
    """Get an assignment submission with all details, including its plagiarism score"""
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
    
    # Writer verification summary (only when the handwriting verification add-on is on)
    from app.core.addons import HANDWRITING_VERIFICATION, addon_enabled

    writer_status = None
    writer_score = None
    if addon_enabled(db, db_submission.institution_id, HANDWRITING_VERIFICATION):
        writer_status, writer_score = writer_summary(db_submission, _latest_verification(db, submission_id))

    # Plagiarism: highest similarity score across all checks for this submission
    from sqlalchemy import func as sqlfunc
    from app.models.plagiarism import PlagiarismCheck
    top_plagiarism = db.query(
        sqlfunc.max(PlagiarismCheck.similarity_score)
    ).filter(
        PlagiarismCheck.submission_id == submission_id
    ).scalar()

    # Set the computed fields on the ORM object; Pydantic serialization picks them up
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
    if assignment.status == "draft":
        raise HTTPException(status_code=404, detail="Assignment not found")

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
    # Only the student's own file from this course: otherwise the text extracted for the
    # plagiarism check (stored on the submission) would let them read a classmate's essay.
    if upload is None or upload.uploader_id != student_id or upload.course_id != assignment.course_id:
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
        # A resubmitted handwritten answer is analysed again by the background task the router
        # queues (it used to run inline here as well, which doubled the work and blocked the request).
        if assignment.requires_handwriting:
            existing_submission.forensic_analysis_completed = False
            existing_submission.forensic_analysis_at = None
            existing_submission.forensic_progress = 0
            existing_submission.ocr_status = 'pending'
        db.add(existing_submission)
        db.commit()
        db.refresh(existing_submission)
        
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

    # Attach the forensic quick-overview scores to each submission
    from app.core.addons import HANDWRITING_VERIFICATION, addon_enabled
    from app.models.plagiarism import PlagiarismCheck
    from sqlalchemy import func as sqlfunc

    writer_on = bool(submissions) and addon_enabled(db, submissions[0].institution_id, HANDWRITING_VERIFICATION)

    for sub in submissions:
        # Writer verification status + similarity score
        sub.writer_verification_status, sub.writer_similarity_score = (
            writer_summary(sub, _latest_verification(db, sub.id)) if writer_on else (None, None)
        )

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
    """Delete an assignment submission and cancel any running plagiarism analysis"""
    from app.utils.task_manager import task_manager

    db_submission = await get_assignment_submission_by_id(db, submission_id)

    # Cancel any running plagiarism analysis for this submission
    if task_manager.is_cancelled(submission_id) or submission_id in task_manager.running_tasks:
        task_manager.cancel_task(submission_id)
        logger.info(f"[DELETE] ⛔ Cancelled plagiarism analysis for submission {submission_id}")

    # Delete submission (plagiarism_checks has CASCADE delete, so its rows go too)
    db.delete(db_submission)
    db.commit()

    logger.info(f"[DELETE] ✓ Deleted submission {submission_id} and related plagiarism data")
    return {"message": "Submission deleted successfully"}

