from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CourseBase(BaseModel):
    name: str
    instructor_id: int


class CourseCreate(CourseBase):
    pass


class CourseUpdate(BaseModel):
    name: str | None = None
    instructor_id: int | None = None
    is_active: bool | None = None


class Course(CourseBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CourseWithInstructor(Course):
    instructor: Optional["User"] = None

    class Config:
        from_attributes = True


class RegisteredCourseBase(BaseModel):
    user_id: int
    course_id: int


class RegisteredCourseCreate(RegisteredCourseBase):
    pass


class RegisteredCourse(RegisteredCourseBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RegisteredCourseWithDetails(RegisteredCourse):
    user: Optional["User"] = None
    course: Optional[Course] = None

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