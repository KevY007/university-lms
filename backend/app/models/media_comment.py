from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .common import ConcreteDataModel, TenantMixin


class MediaComment(TenantMixin, ConcreteDataModel):
    __tablename__ = "media_comments"

    upload_id           = Column(Integer, ForeignKey("course_uploads.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id           = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id           = Column(Integer, ForeignKey("media_comments.id", ondelete="CASCADE"), nullable=True, index=True)
    content             = Column(Text, nullable=False)
    is_pinned           = Column(Boolean, default=False, nullable=False)
    is_deleted          = Column(Boolean, default=False, nullable=False)  # soft-delete keeps thread intact
    is_highlighted      = Column(Boolean, default=False, nullable=False)  # faculty marks as answered
    like_count          = Column(Integer, default=0, nullable=False)
    author_name_snap    = Column(String(255), nullable=True)   # denormalized at creation
    author_role_snap    = Column(String(50),  nullable=True)   # denormalized at creation

    author = relationship("User", foreign_keys=[author_id])

    def __repr__(self):
        return f"MediaComment(id={self.id}, upload={self.upload_id}, author={self.author_id})"


class MediaCommentLike(TenantMixin, ConcreteDataModel):
    __tablename__ = "media_comment_likes"
    __table_args__ = (UniqueConstraint("comment_id", "user_id", name="uq_media_comment_like"),)

    comment_id = Column(Integer, ForeignKey("media_comments.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id    = Column(Integer, ForeignKey("users.id",          ondelete="CASCADE"), nullable=False, index=True)


class MediaCommentReport(TenantMixin, ConcreteDataModel):
    __tablename__ = "media_comment_reports"
    __table_args__ = (UniqueConstraint("comment_id", "user_id", name="uq_media_comment_report"),)

    comment_id = Column(Integer, ForeignKey("media_comments.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id    = Column(Integer, ForeignKey("users.id",          ondelete="CASCADE"), nullable=False, index=True)
    reason     = Column(String(500), nullable=True)
