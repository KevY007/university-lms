from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel


class CourseBase(BaseModel):
    name: str
    instructor_id: int
    semester: str | None = None
    year: int | None = None
    room_number: str | None = None
    schedule_days: str | None = None
    schedule_time: str | None = None
    max_seats: int = 30
    prerequisite_names: str | None = None


class CourseCreate(CourseBase):
    pass


class CourseUpdate(BaseModel):
    name: str | None = None
    instructor_id: int | None = None
    is_active: bool | None = None
    semester: str | None = None
    year: int | None = None
    room_number: str | None = None
    schedule_days: str | None = None
    schedule_time: str | None = None
    max_seats: int | None = None
    prerequisite_names: str | None = None


class Course(CourseBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CourseWithInstructor(Course):
    instructor: Optional["User"] = None
    enrolled_count: int = 0

    class Config:
        from_attributes = True


class RegisteredCourseBase(BaseModel):
    user_id: int
    course_id: int


class RegisteredCourseCreate(RegisteredCourseBase):
    pass


class RegisteredCourse(RegisteredCourseBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RegisteredCourseWithDetails(RegisteredCourse):
    user: Optional["User"] = None
    course: Optional[CourseWithInstructor] = None

    class Config:
        from_attributes = True


# Forward reference to avoid circular imports
from app.schemas.user import User

# Update forward references
CourseWithInstructor.model_rebuild()
RegisteredCourseWithDetails.model_rebuild()


class CoursesResponse(BaseModel):
    items: list[CourseWithInstructor]
    total: int
    active_count: int
    inactive_count: int


class RegisteredCoursesResponse(BaseModel):
    items: list[RegisteredCourseWithDetails]
    total: int
    active_count: int
    inactive_count: int


# Semester config schemas
class SemesterConfigResponse(BaseModel):
    current_semester: str
    current_year: int
    is_self_registration_open: bool

    class Config:
        from_attributes = True


class SemesterAdvanceResponse(BaseModel):
    previous_semester: str
    previous_year: int
    new_semester: str
    new_year: int
    courses_deactivated: int