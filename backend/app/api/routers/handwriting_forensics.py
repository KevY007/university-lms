"""
API Router for Handwriting Forensics System
Handles baseline enrollment, forensic analysis, and reporting
"""

from typing import Annotated, Optional
from fastapi import APIRouter, Depends, HTTPException, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import handwriting_forensics as forensics_functions
from app.core import course_access
from app.core.addons import HANDWRITING_VERIFICATION, require_addon
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.handwriting_forensics import (
    BaselineEnrollmentStatus,
    BaselineSampleQualityResponse,
    ForensicReport,
    AnalyzeSubmissionResponse,
    HandwritingBaselineSample,
)
from app.utils.constant.globals import UserRole
from app.models.course import Course
from app.models.user import User
from app.utils.audit import log_audit


# Handwriting verification is a per-institution add-on enabled by the platform administrator:
# every route here answers 403 for an institution that doesn't have it.
router = APIRouter(
    prefix="/forensics",
    tags=["handwriting-forensics"],
    dependencies=[Depends(require_addon(HANDWRITING_VERIFICATION))],
)


def _manageable_submission(db: Session, user: User, submission_id: int):
    """The submission, if ``user`` may manage its course (the course's teacher, or an admin).
    Anyone else gets 404, so submission ids don't reveal which courses other teachers run."""
    from app.models.assignment import Assignment, AssignmentSubmission

    submission = db.query(AssignmentSubmission).filter(AssignmentSubmission.id == submission_id).first()
    assignment = (
        db.query(Assignment).filter(Assignment.id == submission.assignment_id).first() if submission else None
    )
    course = db.query(Course).filter(Course.id == assignment.course_id).first() if assignment else None
    if submission is None or course is None or not course_access.is_course_manager(user, course):
        raise HTTPException(status_code=404, detail="Submission not found")
    return submission, course


def _audit(user: User, action: str, resource_type: str, resource_id=None, name=None, details=None) -> None:
    log_audit(
        user_id=user.id, user_email=user.email, user_role=str(user.role),
        action=action, resource_type=resource_type, resource_id=resource_id,
        resource_name=name, details=details,
    )


# ==================== Student Baseline Enrollment ====================

@router.post("/enroll/baseline-sample/", response_model=BaselineSampleQualityResponse)
async def upload_baseline_sample(
    sample_number: int = Form(..., ge=1, le=5, description="Sample number (1-5)"),
    file: UploadFile = File(..., description="Handwriting sample image"),
    db: Session = Depends(get_db),
    current_user: User = Depends(auth_functions.get_current_user)
):
    """
    Upload a handwriting baseline sample (students only)
    Quality validation is enforced - low quality samples are rejected
    Students need 3-5 approved samples for complete enrollment
    """
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(
            status_code=403,
            detail="Only students can upload baseline samples"
        )
    
    # Validate file type
    if not file.content_type or not file.content_type.startswith('image/'):
        raise HTTPException(
            status_code=400,
            detail="File must be an image (JPG, PNG, etc.)"
        )
    
    result = await forensics_functions.create_baseline_sample(
        db=db,
        student_id=current_user.id,
        sample_number=sample_number,
        file=file
    )
    _audit(current_user, "UPLOAD", "BASELINE_SAMPLE", None, f"Baseline sample {sample_number}",
           {"sample_number": sample_number, "status": result.status})
    return result


@router.get("/enrollment-status/", response_model=BaselineEnrollmentStatus)
async def get_enrollment_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(auth_functions.get_current_user)
):
    """
    Get current user's baseline enrollment status
    Shows number of submitted, approved, and rejected samples
    """
    return await forensics_functions.get_baseline_enrollment_status(
        db=db,
        student_id=current_user.id
    )


@router.get("/enrollment-status/{student_id}/", response_model=BaselineEnrollmentStatus)
async def get_student_enrollment_status(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Get a specific student's baseline enrollment status (Admin, or a teacher of that student)
    """
    course_access.require_student_access(db, current_user, student_id)
    return await forensics_functions.get_baseline_enrollment_status(
        db=db,
        student_id=student_id
    )


@router.post("/baseline-sample/{sample_id}/approve/")
async def approve_baseline_sample(
    sample_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.ADMIN]))
):
    """
    Approve a baseline sample (Admin only)
    """
    result = await forensics_functions.approve_baseline_sample(
        db=db,
        sample_id=sample_id
    )
    _audit(current_user, "UPDATE", "BASELINE_SAMPLE", sample_id, details={"decision": "approved"})
    return result


@router.post("/baseline-sample/{sample_id}/disapprove/")
async def disapprove_baseline_sample(
    sample_id: int,
    rejection_reason: str = Form(..., description="Reason for rejection"),
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.ADMIN]))
):
    """
    Disapprove a baseline sample with a reason (Admin only)
    """
    result = await forensics_functions.disapprove_baseline_sample(
        db=db,
        sample_id=sample_id,
        rejection_reason=rejection_reason
    )
    _audit(current_user, "UPDATE", "BASELINE_SAMPLE", sample_id,
           details={"decision": "disapproved", "reason": rejection_reason})
    return result


@router.delete("/baseline-sample/{sample_id}/")
async def delete_baseline_sample(
    sample_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth_functions.get_current_user)
):
    """
    Delete a baseline sample
    Students can delete their own samples (pending/rejected only, not approved)
    Admins can delete any sample
    """
    result = await forensics_functions.delete_baseline_sample(
        db=db,
        sample_id=sample_id,
        current_user=current_user
    )
    _audit(current_user, "DELETE", "BASELINE_SAMPLE", sample_id)
    return result


@router.get("/baseline-sample/{sample_id}/image/")
async def get_baseline_sample_image(
    sample_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))
):
    """
    Get the image path for a baseline sample (Admin, or a teacher of the student)
    """
    from app.models.handwriting_forensics import HandwritingBaselineSample

    sample = db.query(HandwritingBaselineSample).filter(HandwritingBaselineSample.id == sample_id).first()
    if sample is None:
        raise HTTPException(status_code=404, detail="Baseline sample not found")
    course_access.require_student_access(db, current_user, sample.student_id)
    return await forensics_functions.get_baseline_sample_image_path(
        db=db,
        sample_id=sample_id
    )


# ==================== Forensic Analysis ====================

@router.post("/analyze-submission/{submission_id}/", response_model=AnalyzeSubmissionResponse)
async def analyze_submission(
    submission_id: int,
    run_ocr: bool = Form(True),
    check_plagiarism: bool = Form(True),
    verify_writer: bool = Form(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Trigger forensic analysis on an assignment submission (Faculty/Admin only)
    Performs OCR, plagiarism detection, and writer verification
    
    This is a synchronous operation - for large batches, consider implementing async tasks
    """
    _manageable_submission(db, current_user, submission_id)
    try:
        report = await forensics_functions.analyze_submission(
            db=db,
            submission_id=submission_id,
            run_ocr=run_ocr,
            check_plagiarism=check_plagiarism,
            verify_writer=verify_writer
        )
        
        _audit(current_user, "UPDATE", "SUBMISSION_FORENSICS", submission_id,
               details={"run_ocr": run_ocr, "check_plagiarism": check_plagiarism, "verify_writer": verify_writer})
        return AnalyzeSubmissionResponse(
            submission_id=submission_id,
            status="completed",
            message="Forensic analysis completed successfully",
            analysis_started_at=None
        )
    except Exception as e:
        return AnalyzeSubmissionResponse(
            submission_id=submission_id,
            status="failed",
            message=f"Analysis failed: {str(e)}",
            analysis_started_at=None
        )


@router.get("/report/{submission_id}/", response_model=Optional[ForensicReport])
async def get_forensic_report(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(auth_functions.get_current_user)
):
    """
    Get forensic analysis report for a submission
    
    - Faculty: submissions of courses they teach; Admin: any submission in the institution
    - Student: Can only view their own submissions
    """
    from app.models.assignment import AssignmentSubmission
    
    # Verify user is authenticated
    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please login."
        )
    
    # Check role-based access
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN, UserRole.STUDENT]:
        raise HTTPException(
            status_code=403,
            detail="Access denied. Faculty, Admin, or Student role required."
        )
    
    # Teachers: only for submissions of courses they teach (admins: any in their institution)
    if current_user.role == UserRole.FACULTY:
        _manageable_submission(db, current_user, submission_id)

    # Check if student is trying to access their own submission
    if current_user.role == UserRole.STUDENT:
        submission = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.id == submission_id
        ).first()
        
        if not submission or submission.student_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only view your own submission reports"
            )
    
    report = await forensics_functions.get_forensic_report(db, submission_id)
    
    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Forensic analysis not yet performed for this submission"
        )
    
    return report


@router.get("/comparison-data/{submission_id}/")
async def get_comparison_data(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Get data for side-by-side comparison view (Faculty/Admin only)
    Returns submission image and baseline sample images for manual review
    """
    _manageable_submission(db, current_user, submission_id)
    return await forensics_functions.get_comparison_data(db, submission_id)


# ==================== Batch Operations ====================

@router.post("/analyze-assignment/{assignment_id}/")
async def analyze_all_submissions_for_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Trigger forensic analysis for all submissions of an assignment
    Useful for batch processing after assignment deadline
    
    Note: This can be slow for large assignments - consider running overnight
    """
    from app.models.assignment import Assignment, AssignmentSubmission

    target = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    target_course = db.query(Course).filter(Course.id == target.course_id).first() if target else None
    if target is None or target_course is None or not course_access.is_course_manager(current_user, target_course):
        raise HTTPException(status_code=404, detail="Assignment not found")

    submissions = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == assignment_id,
        AssignmentSubmission.forensic_analysis_completed == False
    ).all()
    
    results = {
        "assignment_id": assignment_id,
        "total_submissions": len(submissions),
        "analyzed": 0,
        "failed": 0,
        "errors": []
    }
    
    for submission in submissions:
        try:
            await forensics_functions.analyze_submission(
                db=db,
                submission_id=submission.id,
                run_ocr=True,
                check_plagiarism=True,
                verify_writer=True
            )
            results["analyzed"] += 1
        except Exception as e:
            results["failed"] += 1
            results["errors"].append({
                "submission_id": submission.id,
                "error": str(e)
            })
    
    _audit(current_user, "UPDATE", "ASSIGNMENT_FORENSICS", assignment_id,
           details={"analyzed": results["analyzed"], "failed": results["failed"]})
    return results


# ==================== Statistics & Overview ====================

@router.get("/statistics/course/{course_id}/")
async def get_course_forensics_statistics(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Get forensics statistics for a course
    Shows plagiarism flags, authenticity issues, etc.
    """
    course_access.require_course_manager(db, current_user, course_access.get_course_or_404(db, course_id))
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.handwriting_forensics import WriterVerificationResult
    from app.models.plagiarism import PlagiarismCheck
    from sqlalchemy import and_, func
    
    # Get all assignments for course
    assignments = db.query(Assignment).filter(
        Assignment.course_id == course_id
    ).all()
    
    assignment_ids = [a.id for a in assignments]
    
    # Handle empty assignments case early
    if not assignment_ids:
        return {
            "course_id": course_id,
            "total_assignments": 0,
            "total_submissions": 0,
            "analyzed_submissions": 0,
            "pending_analysis": 0,
            "plagiarism_flagged": 0,
            "authenticity_flagged": 0,
            "overall_integrity_score": 100.0
        }
    
    # Get all submissions for these assignments
    submissions = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id.in_(assignment_ids)
    ).all()
    
    submission_ids = [s.id for s in submissions]
    
    # Handle empty submissions case
    if not submission_ids:
        return {
            "course_id": course_id,
            "total_assignments": len(assignments),
            "total_submissions": 0,
            "analyzed_submissions": 0,
            "pending_analysis": 0,
            "plagiarism_flagged": 0,
            "authenticity_flagged": 0,
            "overall_integrity_score": 100.0
        }
    
    # Plagiarism statistics
    plagiarism_flagged = db.query(PlagiarismCheck).filter(
        and_(
            PlagiarismCheck.submission_id.in_(submission_ids),
            PlagiarismCheck.flagged == True
        )
    ).count()
    
    # Writer verification statistics
    writer_flagged = db.query(WriterVerificationResult).filter(
        and_(
            WriterVerificationResult.submission_id.in_(submission_ids),
            WriterVerificationResult.flagged == True
        )
    ).count()
    
    # Analysis completion - count submissions that have either plagiarism checks or writer verification
    analyzed_plagiarism = db.query(PlagiarismCheck.submission_id).filter(
        PlagiarismCheck.submission_id.in_(submission_ids)
    ).distinct().count()
    
    analyzed_writer = db.query(WriterVerificationResult.submission_id).filter(
        WriterVerificationResult.submission_id.in_(submission_ids)
    ).distinct().count()
    
    # A submission is considered analyzed if it has either type of check
    analyzed = max(analyzed_plagiarism, analyzed_writer)
    
    return {
        "course_id": course_id,
        "total_assignments": len(assignments),
        "total_submissions": len(submissions),
        "analyzed_submissions": analyzed,
        "pending_analysis": len(submissions) - analyzed,
        "plagiarism_flagged": plagiarism_flagged,
        "authenticity_flagged": writer_flagged,
        "overall_integrity_score": round(
            ((len(submissions) - plagiarism_flagged - writer_flagged) / len(submissions) * 100)
            if len(submissions) > 0 else 100,
            2
        )
    }


@router.get("/flagged-submissions/course/{course_id}/")
async def get_flagged_submissions(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Get all flagged submissions for a course (for faculty review queue)
    """
    course_access.require_course_manager(db, current_user, course_access.get_course_or_404(db, course_id))
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.handwriting_forensics import WriterVerificationResult
    from app.models.plagiarism import PlagiarismCheck
    from sqlalchemy import and_
    
    # Get all assignments for course
    assignments = db.query(Assignment).filter(
        Assignment.course_id == course_id
    ).all()
    
    assignment_ids = [a.id for a in assignments]
    
    # Handle empty assignments case
    if not assignment_ids:
        return {
            "course_id": course_id,
            "total_flagged": 0,
            "submissions": []
        }
    
    # Get flagged plagiarism checks
    flagged_plagiarism = db.query(PlagiarismCheck).filter(
        PlagiarismCheck.flagged == True
    ).all()
    
    plagiarism_submission_ids = [p.submission_id for p in flagged_plagiarism]
    
    # Get flagged writer verifications
    flagged_writer = db.query(WriterVerificationResult).filter(
        WriterVerificationResult.flagged == True
    ).all()
    
    writer_submission_ids = [w.submission_id for w in flagged_writer]
    
    # Get all flagged submissions
    all_flagged_ids = set(plagiarism_submission_ids + writer_submission_ids)
    
    # Handle empty flagged IDs
    if not all_flagged_ids:
        return {
            "course_id": course_id,
            "total_flagged": 0,
            "submissions": []
        }
    
    flagged_submissions = db.query(AssignmentSubmission).filter(
        and_(
            AssignmentSubmission.assignment_id.in_(assignment_ids),
            AssignmentSubmission.id.in_(all_flagged_ids)
        )
    ).all()
    
    return {
        "course_id": course_id,
        "total_flagged": len(flagged_submissions),
        "submissions": [
            {
                "submission_id": sub.id,
                "assignment_id": sub.assignment_id,
                "assignment_title": next((a.title for a in assignments if a.id == sub.assignment_id), None),
                "student_id": sub.student_id,
                "student_name": f"{sub.student.first_name} {sub.student.last_name}" if sub.student else None,
                "flagged_for": {
                    "plagiarism": sub.id in plagiarism_submission_ids,
                    "authenticity": sub.id in writer_submission_ids
                },
                "submission_time": sub.submission_time,
                "submitted_at": sub.submission_time
            }
            for sub in flagged_submissions
        ]
    }
