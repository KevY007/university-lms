from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, field_validator, model_serializer

from app.core.viewer import can_see_meeting_url
from app.utils.meeting_url import normalize_meeting_url


class CourseScheduleSlot(BaseModel):
    """One weekday's class session: its own room + time range.

    `schedule_time` is a "HH:MM-HH:MM" range (same format as the legacy field),
    so a course can meet at different times / rooms on different days.
    """
    day: str                       # "Mon".."Sat"
    room_id: int | None = None     # registry room (preferred; room_number mirrors its name)
    room_number: str | None = None
    schedule_time: str             # "HH:MM-HH:MM"

    class Config:
        from_attributes = True


class CourseBase(BaseModel):
    name: str
    instructor_id: int
    semester: str | None = None
    year: int | None = None
    # Legacy denormalized summary (kept in sync from `schedules`). Optional on input.
    room_number: str | None = None
    schedule_days: str | None = None
    schedule_time: str | None = None
    max_seats: int = 30
    prerequisite_names: str | None = None
    # https link to the online class; only enrolled students, the teacher and admins ever see it
    meeting_url: str | None = None

    @field_validator("meeting_url", mode="before")
    @classmethod
    def _check_meeting_url(cls, value):
        return normalize_meeting_url(value)


class CourseCreate(CourseBase):
    # Per-day schedule (source of truth). 1-6 slots, one per weekday.
    schedules: Optional[List[CourseScheduleSlot]] = None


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
    meeting_url: str | None = None
    # If provided, replaces the course's per-day schedule wholesale.
    schedules: Optional[List[CourseScheduleSlot]] = None

    @field_validator("meeting_url", mode="before")
    @classmethod
    def _check_meeting_url(cls, value):
        return normalize_meeting_url(value)


class Course(CourseBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    schedules: List[CourseScheduleSlot] = []

    @model_serializer(mode="wrap")
    def _hide_meeting_url(self, handler):
        data = handler(self)
        if isinstance(data, dict) and data.get("meeting_url") and not can_see_meeting_url(self.id, self.instructor_id):
            data["meeting_url"] = None
        return data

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