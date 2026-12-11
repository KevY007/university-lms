"""Institution (tenant) and platform-level tables.

``institutions``, ``platform_settings`` are global (no ``institution_id``). ``user_invites`` and
``ai_usage`` are tenant-owned.
"""
from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func

from app.core.database import Base
from app.models.common import TenantMixin


class Institution(Base):
    __tablename__ = "institutions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    slug = Column(String(63), nullable=False, unique=True, index=True)
    logo_key = Column(String(500), nullable=True)
    timezone = Column(String(64), nullable=False, default="UTC", server_default="UTC")
    contact_email = Column(String(255), nullable=True)
    plan = Column(String(30), nullable=False, default="free", server_default="free")
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    suspended_reason = Column(Text, nullable=True)
    max_users = Column(Integer, nullable=True)  # NULL = unlimited
    ai_enabled = Column(Boolean, nullable=False, default=True, server_default="true")  # platform allows AI
    ai_admin_enabled = Column(Boolean, nullable=False, default=True, server_default="true")  # institution admin switch
    ai_daily_quota = Column(Integer, nullable=True)  # LLM calls per UTC day; NULL = unlimited
    # Enabled add-on keys (see app/core/addons.py); managed by the platform administrator only.
    addons = Column(JSON, nullable=False, default=list, server_default="[]")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"Institution(id={self.id}, slug={self.slug})"


class PlatformSetting(Base):
    """Key/value platform configuration (e.g. ``signup_enabled``)."""

    __tablename__ = "platform_settings"

    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class UserInvite(TenantMixin, Base):
    __tablename__ = "user_invites"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String(255), nullable=False, index=True)
    role = Column(String(20), nullable=False, default="Student")
    first_name = Column(String(50), nullable=True)
    last_name = Column(String(50), nullable=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AiUsage(TenantMixin, Base):
    """One row per successful LLM call, used for institution quotas and usage views."""

    __tablename__ = "ai_usage"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    task = Column(String(30), nullable=False)
    model = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
