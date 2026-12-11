import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import declared_attr

from app.core.database import Base
from app.core.tenancy import TenantScoped


class CommonModel(Base):
    __abstract__ = True

    # id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConcreteDataModel(Base):
    """Base model for concrete data that should be hard-deleted, not soft-deleted.
    This includes submissions, course uploads, etc. - data that doesn't need is_active."""
    __abstract__ = True

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TenantMixin(TenantScoped):
    """Row belongs to exactly one institution (``institution_id`` NOT NULL).

    Stamped automatically on insert and filtered automatically on every query by
    ``app.core.tenancy``. Put it FIRST in the class bases.
    """

    @declared_attr
    def institution_id(cls):
        return Column(
            Integer,
            ForeignKey("institutions.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )


class OptionalTenantMixin(TenantScoped):
    """Like ``TenantMixin`` but nullable: platform admins and platform-level audit rows
    belong to no institution."""

    @declared_attr
    def institution_id(cls):
        return Column(
            Integer,
            ForeignKey("institutions.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        )
