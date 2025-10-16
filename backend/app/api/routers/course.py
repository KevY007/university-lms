from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions

from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from app.schemas.course import (
    Course,
    CourseCreate,
    CourseUpdate,
    CourseWithInstructor,
    RegisteredCourse,
    RegisteredCourseCreate,
    RegisteredCourseWithDetails,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


# Course endpoints
@router.post("/", response_model=Course)
async def create_course(
    course: CourseCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new course (Admin only)"""
    # Check if user has permission to create courses
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.create_course(db, course)


@router.get("/", response_model=list[CourseWithInstructor])
async def get_all_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    """Get all courses with instructor details"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_courses_with_instructor(db, skip, pagination.size)


@router.get("/active/", response_model=list[CourseWithInstructor])
async def get_all_active_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    """Get all active courses with instructor details"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_active_courses_with_instructor(db, skip, pagination.size)


@router.get("/inactive/", response_model=list[CourseWithInstructor])
async def get_all_inactive_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    """Get all inactive courses with instructor details"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_inactive_courses_with_instructor(db, skip, pagination.size)


@router.get("/my-courses/", response_model=list[RegisteredCourseWithDetails])
async def get_my_registered_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's registered courses"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_user(db, current_user.id, skip, pagination.size)


@router.get("/instructor/{instructor_id}/", response_model=list[Course])
async def get_courses_by_instructor(
    instructor_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    """Get all courses taught by a specific instructor"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_courses_by_instructor(db, instructor_id, skip, pagination.size)


@router.get("/{course_id}/", response_model=CourseWithInstructor)
async def get_course_by_id(
    course_id: int,
    db: Session = Depends(get_db),
):
    """Get a specific course by ID with instructor details"""
    return await course_functions.get_course_with_instructor(db, course_id)


@router.patch(
    "/{course_id}/",
    response_model=Course,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN]))],
)
async def update_course(
    course_id: int,
    course: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Update a course (Admin only)"""
    return await course_functions.update_course(db, course_id, course)


@router.delete(
    "/{course_id}/",
    dependencies=[Depends(RoleChecker([UserRole.ADMIN]))],
)
async def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a course (Admin only)"""
    return await course_functions.delete_course(db, course_id)


# Course registration endpoints
@router.post("/register/", response_model=RegisteredCourse)
async def register_for_course(
    registration: RegisteredCourseCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Register for a course (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.create_registered_course(db, registration)


@router.get("/user/{user_id}/courses/", response_model=list[RegisteredCourseWithDetails])
async def get_user_registered_courses(
    user_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific user's registered courses (Admin/Faculty only or own courses)"""

    if (current_user.role != UserRole.ADMIN and current_user.role != UserRole.FACULTY) and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Can only view your own courses")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_user(db, user_id, skip, pagination.size)


@router.get("/{course_id}/students/", response_model=list[RegisteredCourseWithDetails])
async def get_course_students(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all students registered for a specific course (Admin all courses / Faculty own course only)"""
    # Check if user has permission to view course students
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    # Faculty can only view students for their own courses
    if current_user.role == UserRole.FACULTY:
        course = await course_functions.get_course_by_id(db, course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(status_code=403, detail="Can only view students for your own courses")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_course(db, course_id, skip, pagination.size)


@router.delete("/register/{registration_id}/")
async def delete_course_registration(
    registration_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a course registration (Admin only)"""
    registration = await course_functions.get_registered_course_by_id(db, registration_id)
    
    # Only admins can delete registrations for others
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only admins can delete course registrations")
    
    return await course_functions.delete_registered_course(db, registration_id)


@router.delete("/{course_id}/unregister/")
async def unregister_from_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Unregister current user from a course"""
    return await course_functions.unregister_user_from_course(db, current_user.id, course_id)