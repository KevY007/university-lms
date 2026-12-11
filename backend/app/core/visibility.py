"""Draft / published visibility rules for quizzes and assignments.

AI-generated quizzes and assignments start as drafts. A draft is visible only
to admins and to the teacher who owns the course; students (and other teachers)
get a 404 as if it did not exist.
"""
from fastapi import HTTPException

from app.utils.constant.globals import UserRole

DRAFT = "draft"
PUBLISHED = "published"


def can_manage_course(user, course) -> bool:
    """Admin, or the faculty member who teaches the course."""
    if user.role == UserRole.ADMIN:
        return True
    return user.role == UserRole.FACULTY and course.instructor_id == user.id


def is_draft(item) -> bool:
    return getattr(item, "status", PUBLISHED) == DRAFT


def ensure_visible(item, user, course, what: str = "Item") -> None:
    """404 when ``item`` is a draft the user may not see."""
    if is_draft(item) and not can_manage_course(user, course):
        raise HTTPException(status_code=404, detail=f"{what} not found")
