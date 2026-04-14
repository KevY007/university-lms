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
    CoursesResponse,
    RegisteredCourse,
    RegisteredCourseCreate,
    RegisteredCourseWithDetails,
    RegisteredCoursesResponse,
    SemesterConfigResponse,
    SemesterAdvanceResponse,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


# ── Semester Config ────────────────────────────────────────────────

@router.get("/semester/current/", response_model=SemesterConfigResponse)
async def get_current_semester(
    db: Session = Depends(get_db),
):
    """Get current active semester info"""
    config = course_functions.get_or_create_semester_config(db)
    return config


@router.post("/semester/advance/", response_model=SemesterAdvanceResponse)
async def advance_semester(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Advance to next semester, deactivating all current courses (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.advance_semester(db)


@router.post("/semester/toggle-registration/", response_model=SemesterConfigResponse)
async def toggle_registration(
    target_state: bool = None,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Toggle self registration open/closed (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.toggle_self_registration(db, target_state)


@router.get("/semester/unique/", response_model=list[dict])
async def get_unique_semesters(
    db: Session = Depends(get_db),
):
    """Get all unique (semester, year) pairs available in courses"""
    return course_functions.get_unique_semesters(db)


# ── Course CRUD ─────────────────────────────────────────────────────

@router.post("/", response_model=Course)
async def create_course(
    course: CourseCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new course (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.create_course(db, course)


@router.get("/", response_model=CoursesResponse)
async def get_all_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses (active and inactive) with instructor details and counts"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_courses_with_instructor(db, skip, pagination.size)


@router.get("/current-semester/", response_model=CoursesResponse)
async def get_current_semester_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get only active courses in the current semester (for students)"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_current_semester_courses_with_instructor(db, skip, pagination.size)


@router.get("/by-name/{course_name}/", response_model=list[CourseWithInstructor])
async def get_courses_by_name(
    course_name: str,
    current_semester_only: bool = False,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses matching a name (for history or alternate sections view)"""
    courses = course_functions.get_courses_by_name(db, course_name)
    course_functions._attach_enrolled_counts(db, courses)
    
    if current_semester_only:
        sem_config = course_functions.get_or_create_semester_config(db)
        courses = [
            c for c in courses 
            if c.semester == sem_config.current_semester and c.year == sem_config.current_year
        ]
        
    return courses


@router.get("/my-courses/", response_model=list[RegisteredCourseWithDetails])
async def get_my_registered_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's registered courses"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_user(db, current_user.id, skip, pagination.size)


@router.get("/registrations/", response_model=RegisteredCoursesResponse)
async def get_all_registered_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all course registrations (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_registered_courses_with_details(db, skip, pagination.size)


@router.get("/instructor/{instructor_id}/", response_model=list[Course])
async def get_courses_by_instructor(
    instructor_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses taught by a specific instructor"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_courses_by_instructor(db, instructor_id, skip, pagination.size)


@router.get("/{course_id}/", response_model=CourseWithInstructor)
async def get_course_by_id(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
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


# ── Registration / Enrollment ──────────────────────────────────────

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


@router.post("/{course_id}/self-register/")
async def self_register_for_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Student self-enrollment — checks seats + prerequisites"""
    if current_user.role not in [UserRole.STUDENT]:
        raise HTTPException(status_code=403, detail="Only students can self-register")
    
    registration = course_functions.self_register_for_course(db, current_user.id, course_id)
    return {"msg": "Successfully enrolled in course", "registration_id": registration.id}


@router.get("/user/{user_id}/courses/", response_model=list[RegisteredCourseWithDetails])
async def get_user_registered_courses(
    user_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific user's registered courses"""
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
    """Get all students registered for a specific course"""
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    if current_user.role == UserRole.FACULTY:
        course = await course_functions.get_course_by_id(db, course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(status_code=403, detail="Can only view students for your own courses")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_course(db, course_id, skip, pagination.size)


@router.get("/{course_id}/students/count/")
async def get_course_student_count(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get the count of students registered for a specific course"""
    course = await course_functions.get_course_by_id(db, course_id)
    from app.models.registered_course import RegisteredCourse as RegisteredCourseModel
    # Student count is public/safe info for registration purposes
    pass
    
    count = (
        db.query(RegisteredCourseModel)
        .filter(RegisteredCourseModel.course_id == course_id)
        .count()
    )
    
    return {"count": count, "max_seats": course.max_seats}


@router.delete("/register/{registration_id}/")
async def delete_course_registration(
    registration_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a course registration (Admin only)"""
    registration = await course_functions.get_registered_course_by_id(db, registration_id)
    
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


@router.post("/{course_id}/enroll/{user_id}/", dependencies=[Depends(RoleChecker([UserRole.ADMIN]))])
async def enroll_user_to_course(
    course_id: int,
    user_id: int,
    db: Session = Depends(get_db),
):
    """Enroll a user to a course (Admin only)"""
    return await course_functions.enroll_user_to_course(db, user_id, course_id)


@router.delete("/{course_id}/enroll/{user_id}/", dependencies=[Depends(RoleChecker([UserRole.ADMIN]))])
async def unenroll_user_from_course(
    course_id: int,
    user_id: int,
    db: Session = Depends(get_db),
):
    """Unenroll a user from a course (Admin only)"""
    return await course_functions.unregister_user_from_course(db, user_id, course_id)