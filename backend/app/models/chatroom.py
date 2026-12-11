from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.common import TenantMixin


class ChatRoomMessage(TenantMixin, Base):
    __tablename__ = "chatroom_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    sender_email = Column(String(255), nullable=True)     # denorm
    sender_role = Column(String(50), nullable=True)

    content = Column(Text, nullable=True)
    # text | file | announcement | poll | system
    message_type = Column(String(20), nullable=False, default="text")

    # Optional file attachment (existing upload system)
    upload_id = Column(Integer, ForeignKey("course_uploads.id", ondelete="SET NULL"), nullable=True)

    # Optional poll reference
    poll_id = Column(Integer, ForeignKey("chatroom_polls.id", ondelete="SET NULL"), nullable=True)

    # Thread parent (for threaded replies)
    parent_id = Column(Integer, ForeignKey("chatroom_messages.id", ondelete="SET NULL"), nullable=True)

    is_pinned = Column(Boolean, default=False, nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    is_announcement = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    sender = relationship("User", foreign_keys=[sender_id])
    replies = relationship("ChatRoomMessage", foreign_keys=[parent_id])
    upload = relationship("CourseUpload", foreign_keys=[upload_id])
    poll = relationship("ChatRoomPoll", foreign_keys=[poll_id])


class ChatRoomPoll(TenantMixin, Base):
    __tablename__ = "chatroom_polls"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    question = Column(Text, nullable=False)
    # [{"id": 1, "text": "Option A"}, {"id": 2, "text": "Option B"}, ...]
    options = Column(JSON, nullable=False)
    is_closed = Column(Boolean, default=False, nullable=False)
    closes_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    votes = relationship("ChatRoomPollVote", back_populates="poll", cascade="all, delete-orphan")
    creator = relationship("User", foreign_keys=[created_by_id])


class ChatRoomPollVote(TenantMixin, Base):
    __tablename__ = "chatroom_poll_votes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    poll_id = Column(Integer, ForeignKey("chatroom_polls.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    option_id = Column(Integer, nullable=False)
    voted_at = Column(DateTime(timezone=True), server_default=func.now())

    poll = relationship("ChatRoomPoll", back_populates="votes")

    __table_args__ = (
        UniqueConstraint("poll_id", "user_id", name="uq_poll_vote"),
    )
