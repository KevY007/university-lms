from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .common import ConcreteDataModel, TenantMixin


class ChatSession(TenantMixin, ConcreteDataModel):
    __tablename__ = "chat_sessions"

    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False, default="New Conversation")
    is_archived = Column(Boolean, default=False, nullable=False)

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id",
    )
    course = relationship("Course", foreign_keys=[course_id])
    user = relationship("User", foreign_keys=[user_id])

    def __repr__(self):
        return f"ChatSession(id={self.id}, course_id={self.course_id}, user_id={self.user_id})"


class ChatMessage(TenantMixin, ConcreteDataModel):
    __tablename__ = "chat_messages"

    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    # JSON list of citations ({ref, upload_id, file_name, page, snippet}) for assistant messages
    sources = Column(Text, nullable=True)

    session = relationship("ChatSession", back_populates="messages")

    def __repr__(self):
        return f"ChatMessage(id={self.id}, session_id={self.session_id}, role={self.role})"
