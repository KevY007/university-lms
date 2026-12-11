from enum import Enum as PythonEnum

from sqlalchemy import Boolean, Column, DateTime, Enum, String

from app.core.database import Base
from app.utils.constant.globals import UserRole

from .common import CommonModel, OptionalTenantMixin


class User(OptionalTenantMixin, CommonModel):
    __tablename__ = "users"

    first_name = Column(String(50), nullable=True)
    last_name = Column(String(50), nullable=True)
    email = Column(String(255), unique=True, index=True)
    password = Column(String(100))
    role = Column(Enum(UserRole), default=UserRole.STUDENT)
    # Platform admins run the whole service and belong to no institution.
    is_platform_admin = Column(Boolean, nullable=False, default=False, server_default="false")
    must_change_password = Column(Boolean, nullable=False, default=False, server_default="false")
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    notifications_seen_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return f"{self.email}"


metadata = Base.metadata
