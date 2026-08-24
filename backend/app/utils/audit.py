"""
Audit logging utility.
Uses its own DB session so audit writes never interfere with the caller's transaction.
All errors are swallowed — audit logging must never break the main request.
"""
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def log_audit(
    *,
    user_id: Optional[int],
    user_email: Optional[str],
    user_role: Optional[str],
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[int] = None,
    resource_name: Optional[str] = None,
    course_id: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> None:
    """
    Write an audit log entry in an independent DB transaction.

    Actions: LOGIN, CREATE, UPDATE, DELETE, UPLOAD, SUBMIT, GENERATE, CHAT, ENROLL
    Resource types: USER, COURSE, QUIZ, ASSIGNMENT, UPLOAD, EXAM, CHAT_SESSION
    """
    try:
        from app.core.database import SessionLocal
        from app.models.audit_log import AuditLog

        # Callers often pass str(user.role), which for the str-Enum renders as
        # "UserRole.ADMIN". Store the clean value ("Admin") so UI role badges
        # and filters match.
        if user_role and "." in user_role:
            user_role = user_role.split(".")[-1]
        if user_role and user_role.isupper():
            user_role = user_role.capitalize()

        record = AuditLog(
            user_id=user_id,
            user_email=user_email,
            user_role=user_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_name=resource_name,
            course_id=course_id,
            details=details,
            ip_address=ip_address,
        )
        db = SessionLocal()
        try:
            db.add(record)
            db.commit()
        except Exception as exc:
            db.rollback()
            raise exc
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"[Audit] Failed to write audit log: {e}")


def audit_user(user) -> Dict[str, Optional[Any]]:
    """Extract id/email/role dict from a user ORM object."""
    return {
        "user_id": getattr(user, "id", None),
        "user_email": getattr(user, "email", None),
        "user_role": getattr(user, "role", None),
    }
