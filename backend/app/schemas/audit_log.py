from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    user_email: Optional[str] = None
    user_role: Optional[str] = None
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[int] = None
    resource_name: Optional[str] = None
    course_id: Optional[int] = None
    details: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AuditLogsResponse(BaseModel):
    logs: List[AuditLogOut]
    total: int
    page: int
    size: int


class StudentActivitySummary(BaseModel):
    student_id: int
    student_email: str
    logins: int
    submissions: int
    uploads: int
    chat_messages: int
    session_pings: int
    estimated_minutes: int  # session_pings × 5
    last_seen: Optional[datetime] = None


class CourseActivityResponse(BaseModel):
    logs: List[AuditLogOut]
    total: int
    page: int
    size: int
    student_summaries: List[StudentActivitySummary]
