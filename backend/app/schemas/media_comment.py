from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class CommentCreate(BaseModel):
    content: str
    parent_id: Optional[int] = None


class CommentUpdate(BaseModel):
    content: str


class ReportCreate(BaseModel):
    reason: Optional[str] = None


class CommentResponse(BaseModel):
    id: int
    upload_id: int
    author_id: int
    parent_id: Optional[int]
    content: str
    is_pinned: bool
    is_deleted: bool
    is_highlighted: bool
    like_count: int
    author_name: str
    author_role: str
    user_has_liked: bool
    reply_count: int
    replies: List["CommentResponse"] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


CommentResponse.model_rebuild()


class CommentsListResponse(BaseModel):
    comments: List[CommentResponse]
    total: int
    page: int
    per_page: int


class AISummaryResponse(BaseModel):
    summary: str
    comment_count: int
