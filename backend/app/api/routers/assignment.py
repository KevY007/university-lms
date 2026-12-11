from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, File, Form, UploadFile, BackgroundTasks

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import assignment as assignment_functions
from app.api.functions import course as course_functions
from app.api.functions import course_upload as upload_functions
from app.api.functions import plagiarism as plagiarism_functions

from app.core.dependencies import get_db
from app.core.visibility import can_manage_course, ensure_visible
from app.models.assignment import AssignmentSubmission as AssignmentSubmissionModel
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from app.schemas.assignment import (
    Assignment,
    AssignmentCreate,
    AssignmentUpdate,
    AssignmentWithDetails,
    AssignmentSubmission,
    AssignmentSubmissionCreate,
    AssignmentSubmissionWithDetails,
    AssignmentSubmissionGrade,
)
from app.schemas.course_upload import CourseUploadCreate
from app.utils.constant.globals import UserRole
from datetime import datetime

router = APIRouter()


# Note: The endpoints below use FormData to support optional file uploads
# This replaces the old JSON-only endpoints for better flexibility

@router.post("/", response_model=Assignment)
async def create_assignment(
    course_id: int = Form(...),
    title: str = Form(...),
    description: Optional[str] = Form(None),
    deadline: str = Form(...),
    lock_after_deadline: bool = Form(True),
    total_marks: str = Form("2.00"),
    requires_handwriting: bool = Form(False),
    requires_typed_plagiarism: bool = Form(False),
    is_coding_assignment: bool = Form(False),
    difficulty: Optional[str] = Form('Medium'),
    status: str = Form('published'),
    file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new assignment with optional file upload (Faculty for own courses, Admin for all courses)"""
    if requires_handwriting:
        # Handwriting verification is a per-institution add-on (403 when it isn't enabled)
        assignment_functions.ensure_handwriting_allowed(db, current_user.institution_id)
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    # Faculty can only create assignments for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only create assignments for your own courses"
        )
    
    # Only Faculty and Admin can create assignments
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Only faculty and admin can create assignments"
        )
    
    # Parse deadline
    try:
        # Handle both ISO format with timezone and datetime-local format without timezone
        if 'Z' in deadline or '+' in deadline or deadline.count('-') > 2:
            deadline_dt = datetime.fromisoformat(deadline.replace('Z', '+00:00'))
        else:
            # datetime-local format without timezone - assume UTC
            deadline_dt = datetime.fromisoformat(deadline)
            # Make it timezone-aware (UTC)
            from datetime import timezone
            deadline_dt = deadline_dt.replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid deadline format: {str(e)}")
    
    # Upload file if provided
    assignment_file_id = None
    if file is not None and hasattr(file, 'filename') and file.filename:
        upload_data = CourseUploadCreate(
            course_id=course_id,
            access_role=UserRole.STUDENT,  # Assignment files are accessible to students
            name=file.filename,
            location="",  # Will be set after file is saved
            is_course_material=False,  # This is an assignment file, not course material
            material_date=None,
        )
        uploaded_file = await upload_functions.create_course_upload(db, upload_data, current_user.id, file)
        assignment_file_id = uploaded_file.id
    
    # Create assignment
    assignment_data = AssignmentCreate(
        course_id=course_id,
        title=title,
        description=description,
        deadline=deadline_dt,
        lock_after_deadline=lock_after_deadline,
        total_marks=total_marks,
        requires_handwriting=requires_handwriting,
        requires_typed_plagiarism=requires_typed_plagiarism,
        is_coding_assignment=is_coding_assignment,
        difficulty=difficulty or 'Medium',
        assignment_file_id=assignment_file_id,
        status=status if status in ('draft', 'published') else 'published',
    )

    created = assignment_functions.create_assignment(db, assignment_data, current_user.id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="ASSIGNMENT", resource_id=created.id,
        resource_name=title, course_id=course_id,
        details={"total_marks": str(total_marks), "difficulty": difficulty},
    )
    return created


@router.get("/course/{course_id}/", response_model=list[AssignmentWithDetails])
async def get_assignments_by_course(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all assignments for a specific course"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    if current_user.role == UserRole.STUDENT and not course_functions.can_view_course_timeline(db, current_user.id, course):
        raise HTTPException(status_code=403, detail="You do not have permission to view assignments for this course")
    
    skip = (pagination.page - 1) * pagination.size
    assignments = assignment_functions.get_assignments_by_course(
        db, course_id, skip, pagination.size, include_drafts=can_manage_course(current_user, course)
    )
    
    # Add submission counts and details
    result = []
    for assignment in assignments:
        assignment_with_details = await assignment_functions.get_assignment_with_details(db, assignment.id)
        result.append(assignment_with_details)
    
    return result


@router.get("/{assignment_id}/", response_model=AssignmentWithDetails)
async def get_assignment_by_id(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific assignment by ID"""
    assignment = await assignment_functions.get_assignment_with_details(db, assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)

    if current_user.role == UserRole.STUDENT:
        if not course_functions.can_view_course_timeline(db, current_user.id, course):
            raise HTTPException(status_code=403, detail="You do not have permission to view assignments for this course")

    ensure_visible(assignment, current_user, course, "Assignment")
    return assignment


async def _set_assignment_status(db: Session, assignment_id: int, current_user, status: str):
    assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="You can only publish assignments for your own courses")
    if status == "draft":
        has_submissions = db.query(AssignmentSubmissionModel).filter(
            AssignmentSubmissionModel.assignment_id == assignment_id
        ).first()
        if has_submissions:
            raise HTTPException(status_code=400, detail="This assignment already has submissions and can't be unpublished")
    if assignment.status != status:
        assignment.status = status
        # The assignment's own file follows its visibility: hidden from students while a draft.
        if assignment.assignment_file_id:
            upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == assignment.assignment_file_id).first()
            if upload is not None:
                upload.access_role = UserRole.STUDENT if status == "published" else UserRole.FACULTY
                db.add(upload)
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
        from app.utils.audit import log_audit
        log_audit(
            user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
            action="UPDATE", resource_type="ASSIGNMENT", resource_id=assignment.id,
            resource_name=assignment.title, course_id=assignment.course_id,
            details={"status": status},
        )
    return assignment


@router.post(
    "/{assignment_id}/publish/",
    response_model=Assignment,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def publish_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Publish a draft assignment so enrolled students can see it (owning teacher or admin)."""
    return await _set_assignment_status(db, assignment_id, current_user, "published")


@router.post(
    "/{assignment_id}/unpublish/",
    response_model=Assignment,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def unpublish_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Move a published assignment back to draft. Refused once students have submitted."""
    return await _set_assignment_status(db, assignment_id, current_user, "draft")


@router.patch(
    "/{assignment_id}/",
    response_model=Assignment,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def update_assignment(
    assignment_id: int,
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    deadline: Optional[str] = Form(None),
    lock_after_deadline: Optional[bool] = Form(None),
    total_marks: Optional[str] = Form(None),
    requires_handwriting: Optional[bool] = Form(None),
    requires_typed_plagiarism: Optional[bool] = Form(None),
    is_coding_assignment: Optional[bool] = Form(None),
    difficulty: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(default=None),
    remove_file: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Update an assignment with optional file upload (Faculty for own courses, Admin for all courses)"""
    if requires_handwriting:
        # Switching it off is always allowed; switching it on needs the add-on
        assignment_functions.ensure_handwriting_allowed(db, current_user.institution_id)
    db_assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    
    # Verify course exists
    course = await course_functions.get_course_by_id(db, db_assignment.course_id)
    
    # Faculty can only update assignments for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only update assignments for your own courses"
        )
    
    # Parse deadline if provided
    deadline_dt = None
    if deadline:
        try:
            # Handle both ISO format with timezone and datetime-local format without timezone
            if 'Z' in deadline or '+' in deadline or deadline.count('-') > 2:
                deadline_dt = datetime.fromisoformat(deadline.replace('Z', '+00:00'))
            else:
                # datetime-local format without timezone - assume UTC
                deadline_dt = datetime.fromisoformat(deadline)
                # Make it timezone-aware (UTC)
                from datetime import timezone
                deadline_dt = deadline_dt.replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError) as e:
            raise HTTPException(status_code=400, detail=f"Invalid deadline format: {str(e)}")
    
    # Handle file upload
    file_id_to_set = None
    should_update_file = False
    if file is not None and hasattr(file, 'filename') and file.filename:
        # Upload new file
        upload_data = CourseUploadCreate(
            course_id=db_assignment.course_id,
            access_role=UserRole.STUDENT,
            name=file.filename,
            location="",
            is_course_material=False,
            material_date=None,
        )
        uploaded_file = await upload_functions.create_course_upload(db, upload_data, current_user.id, file)
        file_id_to_set = uploaded_file.id
        should_update_file = True
    elif remove_file:
        # Remove existing file
        file_id_to_set = None
        should_update_file = True
    
    # Create update data - only include fields that were actually provided
    update_dict = {}
    if title is not None:
        update_dict['title'] = title
    if description is not None:
        update_dict['description'] = description
    if deadline_dt is not None:
        update_dict['deadline'] = deadline_dt
    if lock_after_deadline is not None:
        update_dict['lock_after_deadline'] = lock_after_deadline
    if total_marks is not None:
        update_dict['total_marks'] = total_marks
    if requires_handwriting is not None:
        update_dict['requires_handwriting'] = requires_handwriting
    if requires_typed_plagiarism is not None:
        update_dict['requires_typed_plagiarism'] = requires_typed_plagiarism
    if is_coding_assignment is not None:
        update_dict['is_coding_assignment'] = is_coding_assignment
    if difficulty is not None:
        update_dict['difficulty'] = difficulty
    if should_update_file:
        update_dict['assignment_file_id'] = file_id_to_set
    
    update_data = AssignmentUpdate(**update_dict)
    
    return await assignment_functions.update_assignment(db, assignment_id, update_data)


@router.delete(
    "/{assignment_id}/",
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete an assignment (Faculty for own courses, Admin for all courses)"""
    db_assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    
    # Verify course exists
    course = await course_functions.get_course_by_id(db, db_assignment.course_id)
    
    # Faculty can only delete assignments for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete assignments for your own courses"
        )
    
    result = await assignment_functions.delete_assignment(db, assignment_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="ASSIGNMENT", resource_id=assignment_id,
        resource_name=db_assignment.title, course_id=db_assignment.course_id,
    )
    return result


# Submission endpoints
@router.post("/submissions/", response_model=AssignmentSubmission)
async def create_assignment_submission(
    submission: AssignmentSubmissionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Submit an assignment (Students only)"""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(
            status_code=403,
            detail="Only students can submit assignments"
        )

    # Create submission first (returns quickly)
    new_submission = await assignment_functions.create_assignment_submission(db, submission, current_user.id)

    # Get the assignment to check whether a plagiarism check is required
    assignment = await assignment_functions.get_assignment_by_id(db, submission.assignment_id)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="SUBMIT", resource_type="ASSIGNMENT", resource_id=submission.assignment_id,
        resource_name=assignment.title, course_id=assignment.course_id,
        details={"submission_id": new_submission.id},
    )

    # Queue the forensic checks as background tasks if required
    from app.core.tenancy import tenant_session
    from app.utils.task_manager import task_manager
    import asyncio
    import logging
    logger = logging.getLogger(__name__)

    from app.core.addons import HANDWRITING_VERIFICATION, addon_enabled

    # Handwriting verification (add-on): OCR, writer verification and handwritten-image plagiarism
    if assignment.requires_handwriting and addon_enabled(db, new_submission.institution_id, HANDWRITING_VERIFICATION):
        hw_institution_id = new_submission.institution_id

        def run_forensics_background():
            # background jobs run on their own session, scoped to the submission's institution
            from app.api.functions import forensic_orchestrator

            bg_db = tenant_session(hw_institution_id)
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                task = loop.create_task(forensic_orchestrator.run_forensic_analysis(new_submission.id, bg_db))
                task_manager.register_task(new_submission.id, task)
                logger.info(f"[SUBMIT] 🚀 Handwriting forensic analysis started for submission {new_submission.id}")
                loop.run_until_complete(task)
            except asyncio.CancelledError:
                logger.info(f"[FORENSICS] ⛔ Forensic analysis cancelled for submission {new_submission.id}")
            except Exception as e:
                logger.error(f"[FORENSICS] ❌ Background forensic analysis failed: {e}")
            finally:
                try:
                    loop.close()
                except:
                    pass
                bg_db.close()

        background_tasks.add_task(run_forensics_background)

    if assignment.requires_typed_plagiarism:
        institution_id = new_submission.institution_id

        def run_text_plagiarism_background():
            # background jobs run on their own session, scoped to the submission's institution
            bg_db = tenant_session(institution_id)
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                task = loop.create_task(plagiarism_functions.run_text_plagiarism_analysis(new_submission.id, bg_db))
                task_manager.register_task(new_submission.id, task)
                logger.info(f"[SUBMIT] 🚀 Text plagiarism analysis started for submission {new_submission.id}")
                loop.run_until_complete(task)
            except asyncio.CancelledError:
                logger.info(f"[TEXT_PLAGIARISM] ⛔ Text plagiarism analysis cancelled for submission {new_submission.id}")
            except Exception as e:
                logger.error(f"[TEXT_PLAGIARISM] ❌ Background text plagiarism analysis failed: {e}")
            finally:
                try:
                    loop.close()
                except:
                    pass
                bg_db.close()

        background_tasks.add_task(run_text_plagiarism_background)

    return new_submission


@router.get("/submissions/assignment/{assignment_id}/", response_model=list[AssignmentSubmissionWithDetails])
async def get_submissions_by_assignment(
    assignment_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all submissions for a specific assignment (Faculty/Admin only)"""
    # Verify assignment exists
    assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    
    # Only Faculty and Admin can view submissions
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Only faculty and admin can view assignment submissions"
        )
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view submissions for your own courses"
        )
    
    skip = (pagination.page - 1) * pagination.size
    submissions = assignment_functions.get_submissions_by_assignment(db, assignment_id, skip, pagination.size)
    
    # Add details
    result = []
    for submission in submissions:
        submission_with_details = await assignment_functions.get_assignment_submission_with_details(db, submission.id)
        result.append(submission_with_details)
    
    return result


@router.get("/submissions/my-submissions/", response_model=list[AssignmentSubmissionWithDetails])
async def get_my_submissions(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's assignment submissions"""
    skip = (pagination.page - 1) * pagination.size
    submissions = assignment_functions.get_submissions_by_student(db, current_user.id, skip, pagination.size)
    
    # Add details
    result = []
    for submission in submissions:
        submission_with_details = await assignment_functions.get_assignment_submission_with_details(db, submission.id)
        result.append(submission_with_details)
    
    return result


@router.get("/submissions/{submission_id}/", response_model=AssignmentSubmissionWithDetails)
async def get_submission_by_id(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific submission by ID"""
    submission = await assignment_functions.get_assignment_submission_with_details(db, submission_id)
    
    # Students can only view their own submissions
    if current_user.role == UserRole.STUDENT and submission.student_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view your own submissions"
        )
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY:
        assignment = await assignment_functions.get_assignment_by_id(db, submission.assignment_id)
        course = await course_functions.get_course_by_id(db, assignment.course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only view submissions for your own courses"
            )
    
    return submission


@router.post(
    "/submissions/{submission_id}/grade/",
    response_model=AssignmentSubmission,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def grade_assignment_submission(
    submission_id: int,
    grade_data: AssignmentSubmissionGrade,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Grade an assignment submission (Faculty/Admin only)"""
    submission = await assignment_functions.get_assignment_submission_by_id(db, submission_id)
    assignment = await assignment_functions.get_assignment_by_id(db, submission.assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    
    # Faculty can only grade submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only grade submissions for your own courses"
        )
    
    return await assignment_functions.grade_assignment_submission(
        db, submission_id, grade_data, current_user.id
    )


@router.get("/submissions/assignment/{assignment_id}/student/{student_id}/", response_model=Optional[AssignmentSubmissionWithDetails])
async def get_student_submission_for_assignment(
    assignment_id: int,
    student_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a student's submission for a specific assignment"""
    # Students can only view their own submissions
    if current_user.role == UserRole.STUDENT and student_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view your own submissions"
        )
    
    # Verify assignment exists
    assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view submissions for your own courses"
        )
    
    submission = await assignment_functions.get_student_submission_for_assignment(
        db, assignment_id, student_id
    )
    
    if submission:
        return await assignment_functions.get_assignment_submission_with_details(db, submission.id)
    return None  # 200 with null body — avoids browser console 404 noise for unsubmitted checks


@router.delete("/submissions/{submission_id}/")
async def delete_assignment_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete an assignment submission (Students can delete their own, Faculty/Admin can delete any for their courses)"""
    submission = await assignment_functions.get_assignment_submission_by_id(db, submission_id)
    assignment = await assignment_functions.get_assignment_by_id(db, submission.assignment_id)
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    
    # Students can only delete their own submissions
    if current_user.role == UserRole.STUDENT and submission.student_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete your own submissions"
        )
    
    # Faculty can only delete submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete submissions for your own courses"
        )
    
    return await assignment_functions.delete_assignment_submission(db, submission_id)


