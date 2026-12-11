from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, func

from app.core.database import Base
from app.models.common import OptionalTenantMixin


class AuditLog(OptionalTenantMixin, Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # User info — denormalised so logs survive user deletion
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    user_email = Column(String(255), nullable=True)
    user_role = Column(String(50), nullable=True)

    # What happened
    action = Column(String(50), nullable=False, index=True)
    # LOGIN | CREATE | UPDATE | DELETE | UPLOAD | SUBMIT | GENERATE | CHAT | ENROLL

    # What resource was affected
    resource_type = Column(String(50), nullable=True, index=True)
    # USER | COURSE | QUIZ | ASSIGNMENT | UPLOAD | EXAM | CHAT_SESSION
    resource_id = Column(Integer, nullable=True)
    resource_name = Column(String(255), nullable=True)

    # Course scope — used to filter faculty-visible logs
    course_id = Column(Integer, nullable=True, index=True)

    # Extra structured info (request payload excerpt, result summary, etc.)
    details = Column(JSON, nullable=True)

    ip_address = Column(String(45), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    __table_args__ = (Index("ix_audit_logs_inst_created", "institution_id", "created_at"),)
