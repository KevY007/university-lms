from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import assignment as assignment_functions
from app.api.functions import course as course_functions

from app.core.dependencies import get_db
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
from app.utils.constant.globals import UserRole

router = APIRouter()


@router.post("/", response_model=Assignment)
async def create_assignment(
    assignment: AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new assignment (Faculty for own courses, Admin for all courses)"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    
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
    
    return assignment_functions.create_assignment(db, assignment, current_user.id)


@router.get("/course/{course_id}/", response_model=list[AssignmentWithDetails])
async def get_assignments_by_course(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all assignments for a specific course"""
    # Verify course exists
    await course_functions.get_course_by_id(db, course_id)
    
    skip = (pagination.page - 1) * pagination.size
    assignments = assignment_functions.get_assignments_by_course(db, course_id, skip, pagination.size)
    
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
    return await assignment_functions.get_assignment_with_details(db, assignment_id)


@router.patch(
    "/{assignment_id}/",
    response_model=Assignment,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def update_assignment(
    assignment_id: int,
    assignment: AssignmentUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Update an assignment (Faculty for own courses, Admin for all courses)"""
    db_assignment = await assignment_functions.get_assignment_by_id(db, assignment_id)
    
    # Verify course exists
    course = await course_functions.get_course_by_id(db, db_assignment.course_id)
    
    # Faculty can only update assignments for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only update assignments for your own courses"
        )
    
    return await assignment_functions.update_assignment(db, assignment_id, assignment)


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
    
    return await assignment_functions.delete_assignment(db, assignment_id)


# Submission endpoints
@router.post("/submissions/", response_model=AssignmentSubmission)
async def create_assignment_submission(
    submission: AssignmentSubmissionCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Submit an assignment (Students only)"""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(
            status_code=403,
            detail="Only students can submit assignments"
        )
    
    return await assignment_functions.create_assignment_submission(db, submission, current_user.id)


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


@router.get("/submissions/assignment/{assignment_id}/student/{student_id}/", response_model=AssignmentSubmissionWithDetails)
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
    raise HTTPException(
        status_code=404,
        detail="No submission found for this assignment"
    )

