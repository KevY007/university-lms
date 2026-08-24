from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.utils.constant.globals import UserRole, MediaType


class CourseUploadBase(BaseModel):
    course_id: int
    access_role: UserRole
    name: str
    location: str
    is_course_material: bool = False
    material_date: Optional[datetime] = None
    media_type: MediaType = MediaType.DOCUMENT


class CourseUploadCreate(BaseModel):
    course_id: int
    access_role: UserRole = UserRole.STUDENT
    name: str
    location: str = ""
    is_course_material: bool = False
    material_date: Optional[datetime] = None
    media_type: MediaType = MediaType.DOCUMENT


class CourseUploadUpdate(BaseModel):
    access_role: UserRole | None = None
    name: str | None = None
    location: str | None = None
    is_course_material: bool | None = None
    material_date: Optional[datetime] = None
    media_type: MediaType | None = None


class CourseUpload(CourseUploadBase):
    id: int
    uploader_id: int
    upload_time: datetime
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CourseUploadWithDetails(CourseUpload):
    course: Optional["Course"] = None
    uploader: Optional["User"] = None

    class Config:
        from_attributes = True


# Forward reference to avoid circular imports
from app.schemas.course import Course
from app.schemas.user import User

# Update forward references
CourseUploadWithDetails.model_rebuild()

