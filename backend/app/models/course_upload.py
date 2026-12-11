from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.course import Course
from app.models.user import User
from app.utils.constant.globals import UserRole
from .common import ConcreteDataModel, TenantMixin


class CourseUpload(TenantMixin, ConcreteDataModel):
    __tablename__ = "course_uploads"

    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    upload_time = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    access_role = Column(Enum(UserRole), default=UserRole.STUDENT)
    name = Column(String(255), nullable=False)
    location = Column(String(500), nullable=False)
    is_course_material = Column(Boolean, default=False, nullable=False)
    material_date = Column(DateTime(timezone=True), nullable=True)
    # Raw string enum — avoids Python enum name/value mismatch with PostgreSQL
    media_type = Column(
        Enum("document", "video", "audio", "image", name="mediatype", create_type=False),
        default="document",
        nullable=False,
    )
    
    # Relationships
    course = relationship("Course", foreign_keys=[course_id])
    uploader = relationship("User", foreign_keys=[uploader_id])

    def __repr__(self):
        return f"CourseUpload(course_id={self.course_id}, uploader_id={self.uploader_id}, access_role={self.access_role})"


metadata = Base.metadata

