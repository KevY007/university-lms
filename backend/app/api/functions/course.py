from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.course import Course as CourseModel
from app.models.registered_course import RegisteredCourse as RegisteredCourseModel
from app.models.user import User as UserModel
from app.schemas.course import CourseCreate, CourseUpdate, RegisteredCourseCreate


# Course functions
async def get_course_by_id(db: Session, course_id: int):
    """Get a course by its ID"""
    db_course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if db_course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return db_course


async def get_course_with_instructor(db: Session, course_id: int):
    """Get a course with instructor details"""
    db_course = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor))
        .filter(CourseModel.id == course_id)
        .first()
    )
    if db_course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return db_course


def create_course(db: Session, course: CourseCreate):
    """Create a new course"""
    # Verify instructor exists
    instructor = db.query(UserModel).filter(UserModel.id == course.instructor_id).first()
    if instructor is None:
        raise HTTPException(status_code=404, detail="Instructor not found")
    
    new_course = CourseModel(
        name=course.name,
        instructor_id=course.instructor_id,
    )
    db.add(new_course)
    db.commit()
    db.refresh(new_course)
    return new_course


def get_all_courses(db: Session, skip: int, limit: int):
    """Get all courses with pagination"""
    return db.query(CourseModel).offset(skip).limit(limit).all()


def get_all_courses_with_instructor(db: Session, skip: int, limit: int):
    """Get all courses with instructor details, including counts"""
    # Get total count
    total = db.query(CourseModel).count()
    
    # Get active and inactive counts
    active_count = db.query(CourseModel).filter(CourseModel.is_active == True).count()
    inactive_count = db.query(CourseModel).filter(CourseModel.is_active == False).count()
    
    # Get paginated courses
    courses = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor))
        .offset(skip)
        .limit(limit)
        .all()
    )
    
    return {
        "items": courses,
        "total": total,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }


async def update_course(db: Session, course_id: int, course: CourseUpdate):
    """Update a course"""
    db_course = await get_course_by_id(db, course_id)
    
    # Verify instructor exists if being updated
    if course.instructor_id is not None:
        instructor = db.query(UserModel).filter(UserModel.id == course.instructor_id).first()
        if instructor is None:
            raise HTTPException(status_code=404, detail="Instructor not found")
    
    updated_data = course.model_dump(exclude_unset=True)
    for key, value in updated_data.items():
        setattr(db_course, key, value)
    
    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    return db_course


async def delete_course(db: Session, course_id: int):
    """Delete a course (soft delete by setting is_active to False)"""
    db_course = await get_course_by_id(db, course_id)
    db_course.is_active = False
    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    return {"msg": f"Course '{db_course.name}' deleted successfully"}


def get_courses_by_instructor(db: Session, instructor_id: int, skip: int, limit: int):
    """Get all courses taught by a specific instructor"""
    return (
        db.query(CourseModel)
        .filter(CourseModel.instructor_id == instructor_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


# RegisteredCourse functions
async def get_registered_course_by_id(db: Session, registration_id: int):
    """Get a registered course by its ID"""
    db_registration = (
        db.query(RegisteredCourseModel)
        .filter(RegisteredCourseModel.id == registration_id)
        .first()
    )
    if db_registration is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    return db_registration


def create_registered_course(db: Session, registration: RegisteredCourseCreate):
    """Register a student for a course (or reactivate if already exists but inactive)"""
    # Verify user and course exist
    user = db.query(UserModel).filter(UserModel.id == registration.user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    
    course = db.query(CourseModel).filter(CourseModel.id == registration.course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Check if already registered
    existing_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == registration.user_id,
            RegisteredCourseModel.course_id == registration.course_id,
        )
        .first()
    )
    if existing_registration:
        # If exists but inactive, reactivate it
        if not existing_registration.is_active:
            existing_registration.is_active = True
            db.add(existing_registration)
            db.commit()
            db.refresh(existing_registration)
            return existing_registration
        else:
            raise HTTPException(
                status_code=400, 
                detail="User is already registered for this course"
            )
    
    new_registration = RegisteredCourseModel(
        user_id=registration.user_id,
        course_id=registration.course_id,
    )
    db.add(new_registration)
    db.commit()
    db.refresh(new_registration)
    return new_registration


def get_registered_courses_by_user(db: Session, user_id: int, skip: int, limit: int):
    """Get all courses registered by a specific user"""
    return (
        db.query(RegisteredCourseModel)
        .options(
            joinedload(RegisteredCourseModel.course).joinedload(CourseModel.instructor)
        )
        .filter(RegisteredCourseModel.user_id == user_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_registered_courses_by_course(db: Session, course_id: int, skip: int, limit: int):
    """Get all students registered for a specific course"""
    return (
        db.query(RegisteredCourseModel)
        .options(joinedload(RegisteredCourseModel.user))
        .filter(RegisteredCourseModel.course_id == course_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


async def delete_registered_course(db: Session, registration_id: int):
    """Delete a course registration (soft delete)"""
    db_registration = await get_registered_course_by_id(db, registration_id)
    db_registration.is_active = False
    db.add(db_registration)
    db.commit()
    db.refresh(db_registration)
    return {"msg": "Course registration deleted successfully"}


async def unregister_user_from_course(db: Session, user_id: int, course_id: int):
    """Unregister a user from a course (sets is_active to False)"""
    db_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            RegisteredCourseModel.course_id == course_id,
        )
        .first()
    )
    if db_registration is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    
    db_registration.is_active = False
    db.add(db_registration)
    db.commit()
    db.refresh(db_registration)
    return {"msg": "Successfully unregistered from course"}


async def enroll_user_to_course(db: Session, user_id: int, course_id: int):
    """Enroll a user to a course (Admin only - can reactivate inactive registrations)"""
    # Verify user and course exist
    user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Check if registration exists
    existing_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            RegisteredCourseModel.course_id == course_id,
        )
        .first()
    )
    
    if existing_registration:
        # Reactivate if inactive
        if not existing_registration.is_active:
            existing_registration.is_active = True
            db.add(existing_registration)
            db.commit()
            db.refresh(existing_registration)
            return {"msg": "User successfully enrolled in course", "registration": existing_registration}
        else:
            raise HTTPException(status_code=400, detail="User is already enrolled in this course")
    
    # Create new registration
    new_registration = RegisteredCourseModel(
        user_id=user_id,
        course_id=course_id,
    )
    db.add(new_registration)
    db.commit()
    db.refresh(new_registration)
    return {"msg": "User successfully enrolled in course", "registration": new_registration}


def get_all_registered_courses_with_details(db: Session, skip: int, limit: int):
    """Get all registered courses with user and course details, including counts"""
    # Get total count
    total = db.query(RegisteredCourseModel).count()
    
    # Get active and inactive counts
    active_count = db.query(RegisteredCourseModel).filter(RegisteredCourseModel.is_active == True).count()
    inactive_count = db.query(RegisteredCourseModel).filter(RegisteredCourseModel.is_active == False).count()
    
    # Get paginated registrations
    registrations = (
        db.query(RegisteredCourseModel)
        .options(
            joinedload(RegisteredCourseModel.user),
            joinedload(RegisteredCourseModel.course).joinedload(CourseModel.instructor)
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    
    return {
        "items": registrations,
        "total": total,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }
