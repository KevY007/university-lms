"""
Audit Log Router
- Admin: full log access with filters
- Faculty: course-scoped logs + enrolled-student login/session activity
- Students: session ping (heartbeat)
"""
from datetime import datetime, timezone
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func as sqlfunc, or_
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core.dependencies import get_db
from app.models.audit_log import AuditLog
from app.models.course import Course as CourseModel
from app.models.registered_course import RegisteredCourse
from app.schemas.audit_log import (
    AuditLogOut,
    AuditLogsResponse,
    CourseActivityResponse,
    StudentActivitySummary,
)
from app.utils.constant.globals import UserRole

router = APIRouter()

# ── Helpers ──────────────────────────────────────────────────────────────────

def _owned_course_ids(db: Session, instructor_id: int) -> List[int]:
    return [
        row.id for row in
        db.query(CourseModel.id).filter(CourseModel.instructor_id == instructor_id).all()
    ]


def _enrolled_student_ids(db: Session, course_id: int) -> List[int]:
    return [
        row.user_id for row in
        db.query(RegisteredCourse.user_id).filter(RegisteredCourse.course_id == course_id).all()
    ]


def _build_student_summaries(db: Session, course_id: int) -> List[StudentActivitySummary]:
    """Per-student activity summary for a specific course."""
    student_ids = _enrolled_student_ids(db, course_id)
    if not student_ids:
        return []

    summaries = []
    for sid in student_ids:
        # Email from any audit log for this user
        email_row = (
            db.query(AuditLog.user_email)
            .filter(AuditLog.user_id == sid, AuditLog.user_email.isnot(None))
            .first()
        )
        email = email_row[0] if email_row else f"user_{sid}"

        def count_action(action: str, scoped_to_course: bool = True) -> int:
            q = db.query(sqlfunc.count(AuditLog.id)).filter(
                AuditLog.user_id == sid,
                AuditLog.action == action,
            )
            if scoped_to_course:
                q = q.filter(AuditLog.course_id == course_id)
            return q.scalar() or 0

        logins = count_action("LOGIN", scoped_to_course=False)
        submissions = count_action("SUBMIT") + count_action("UPLOAD")
        uploads = count_action("UPLOAD")
        chats = count_action("CHAT")
        pings = count_action("SESSION")

        last_row = (
            db.query(sqlfunc.max(AuditLog.created_at))
            .filter(AuditLog.user_id == sid)
            .scalar()
        )

        summaries.append(
            StudentActivitySummary(
                student_id=sid,
                student_email=email,
                logins=logins,
                submissions=submissions,
                uploads=uploads,
                chat_messages=chats,
                session_pings=pings,
                estimated_minutes=pings * 5,
                last_seen=last_row,
            )
        )

    # Sort by last_seen descending
    summaries.sort(key=lambda s: s.last_seen or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return summaries


# ── Admin: generic log endpoint ───────────────────────────────────────────────

@router.get("/", response_model=AuditLogsResponse)
async def get_audit_logs(
    action: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    course_id: Optional[int] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Admin: full log. Faculty: redirected to /course/{id}/ — use that endpoint instead."""
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Access denied")

    q = db.query(AuditLog)

    if current_user.role == UserRole.FACULTY:
        owned = _owned_course_ids(db, current_user.id)
        if not owned:
            return AuditLogsResponse(logs=[], total=0, page=page, size=size)
        if course_id and course_id not in owned:
            raise HTTPException(status_code=403, detail="Access denied to that course's logs")
        scope = [course_id] if course_id else owned
        q = q.filter(AuditLog.course_id.in_(scope))
    elif course_id:
        q = q.filter(AuditLog.course_id == course_id)

    if action:
        q = q.filter(AuditLog.action == action.upper())
    if resource_type:
        q = q.filter(AuditLog.resource_type == resource_type.upper())
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if date_from:
        q = q.filter(AuditLog.created_at >= date_from)
    if date_to:
        q = q.filter(AuditLog.created_at <= date_to)

    total = q.count()
    logs = q.order_by(AuditLog.created_at.desc()).offset((page - 1) * size).limit(size).all()
    return AuditLogsResponse(logs=logs, total=total, page=page, size=size)


# ── Faculty: rich course-activity view ───────────────────────────────────────

@router.get("/course/{course_id}/", response_model=CourseActivityResponse)
async def get_course_activity(
    course_id: int,
    action: Optional[str] = Query(None),
    student_id: Optional[int] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Faculty / Admin: combined view for a specific course.
    Returns:
      - All logs where course_id matches (submissions, uploads, chats, AI gen, etc.)
      - Login and session logs for students enrolled in this course
      - Per-student activity summary
    """
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Access denied")

    if current_user.role == UserRole.FACULTY:
        course = db.query(CourseModel).filter_by(id=course_id).first()
        if not course or course.instructor_id != current_user.id:
            raise HTTPException(status_code=403, detail="You can only view logs for your own courses")

    # Enrolled student IDs (for login/session visibility)
    enrolled_ids = _enrolled_student_ids(db, course_id)

    # Combined query:
    # row matches if:
    #   (a) course_id = this course   OR
    #   (b) action IN (LOGIN, SESSION) AND user_id IN enrolled students
    from sqlalchemy import and_, false as sql_false

    login_clause = (
        and_(
            AuditLog.action.in_(["LOGIN", "SESSION"]),
            AuditLog.user_id.in_(enrolled_ids),
        )
        if enrolled_ids
        else sql_false()
    )

    q = db.query(AuditLog).filter(
        or_(AuditLog.course_id == course_id, login_clause)
    )

    if action:
        q = q.filter(AuditLog.action == action.upper())
    if student_id:
        q = q.filter(AuditLog.user_id == student_id)
    if date_from:
        q = q.filter(AuditLog.created_at >= date_from)
    if date_to:
        q = q.filter(AuditLog.created_at <= date_to)

    total = q.count()
    logs = q.order_by(AuditLog.created_at.desc()).offset((page - 1) * size).limit(size).all()

    # Build student summaries only on page 1 (expensive, but cached by browser)
    summaries = _build_student_summaries(db, course_id) if page == 1 else []

    return CourseActivityResponse(
        logs=logs,
        total=total,
        page=page,
        size=size,
        student_summaries=summaries,
    )


# ── Session ping (heartbeat) ─────────────────────────────────────────────────

@router.post("/session-ping/")
async def session_ping(
    course_id: Optional[int] = Query(None, description="Course page currently open"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Student heartbeat — call every 5 minutes while LMS tab is active.
    Each ping records 5 minutes of estimated LMS time.
    """
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id,
        user_email=current_user.email,
        user_role=str(current_user.role),
        action="SESSION",
        resource_type="LMS",
        course_id=course_id,
        details={"page": "course" if course_id else "general", "minutes": 5},
    )
    return {"ok": True}


# ── Admin stats widget ────────────────────────────────────────────────────────

@router.get("/stats/", response_model=dict)
async def get_audit_stats(
    course_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Summary counts by action type."""
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Access denied")

    q = db.query(AuditLog.action, sqlfunc.count(AuditLog.id).label("count"))

    if current_user.role == UserRole.FACULTY:
        owned = _owned_course_ids(db, current_user.id)
        if course_id and course_id not in owned:
            raise HTTPException(status_code=403, detail="Access denied")
        scope = [course_id] if course_id else owned
        q = q.filter(AuditLog.course_id.in_(scope))
    elif course_id:
        q = q.filter(AuditLog.course_id == course_id)

    rows = q.group_by(AuditLog.action).all()
    return {row.action: row.count for row in rows}
