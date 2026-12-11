"""Uniform "not found" for ids that belong to another institution.

Every route whose path contains a resource id (``/courses/{course_id}/...``,
``/assignments/submissions/{submission_id}/...``) first has those ids checked through the
caller's scoped session. An id from another institution simply does not exist for the caller, so
the answer is 404 before any handler code runs; no handler can forget the check.
"""
from __future__ import annotations

from fastapi import Depends, HTTPException
from starlette.requests import HTTPConnection
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core.dependencies import get_db


def _resources() -> dict:
    # imported lazily: models import this package's siblings
    from app.models.announcement import Announcement
    from app.models.assignment import Assignment
    from app.models.chat import ChatSession
    from app.models.chatroom import ChatRoomMessage, ChatRoomPoll
    from app.models.course import Course
    from app.models.course_objective import CourseObjective
    from app.models.course_upload import CourseUpload
    from app.models.handwriting_forensics import HandwritingBaselineSample
    from app.models.media_comment import MediaComment
    from app.models.quiz import Quiz
    from app.models.registered_course import RegisteredCourse
    from app.models.room import Room
    from app.models.teacher_review import ReviewDispute, TeacherReview
    from app.models.user import User
    from app.models.weekly_roadmap import WeeklyRoadmap

    return {
        "course_id": Course,
        "upload_id": CourseUpload,
        "assignment_id": Assignment,
        "quiz_id": Quiz,
        "user_id": User,
        "student_id": User,
        "instructor_id": User,
        "session_id": ChatSession,
        "announcement_id": Announcement,
        "clo_id": CourseObjective,
        "room_id": Room,
        "poll_id": ChatRoomPoll,
        "message_id": ChatRoomMessage,
        "comment_id": MediaComment,
        "review_id": TeacherReview,
        "dispute_id": ReviewDispute,
        "week_id": WeeklyRoadmap,
        "registration_id": RegisteredCourse,
        "sample_id": HandwritingBaselineSample,
    }


_LABELS = {
    "course_id": "Course", "upload_id": "Course upload", "assignment_id": "Assignment", "quiz_id": "Quiz",
    "user_id": "User", "student_id": "User", "instructor_id": "User", "session_id": "Chat session",
    "announcement_id": "Announcement", "clo_id": "Learning objective", "room_id": "Room", "poll_id": "Poll",
    "message_id": "Message", "comment_id": "Comment", "review_id": "Review", "dispute_id": "Dispute",
    "week_id": "Roadmap week", "registration_id": "Registration", "submission_id": "Submission",
    "sample_id": "Baseline sample",
}


def _submission_model(path: str):
    from app.models.assignment import AssignmentSubmission
    from app.models.quiz import QuizSubmission

    return QuizSubmission if "/quizzes/" in path else AssignmentSubmission


def _bearer(request: HTTPConnection):
    """Token from ``Authorization: Bearer`` (HTTP) or ``?token=`` (media/WebSocket)."""
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    return request.query_params.get("token")


async def tenant_path_guard(
    request: HTTPConnection,
    db: Session = Depends(get_db),
) -> None:
    params = request.path_params
    if not params:
        return
    resources = _resources()
    wanted = {k: v for k, v in params.items() if k in resources or k == "submission_id"}
    if not wanted:
        return
    token = _bearer(request)
    if not token:
        return  # unauthenticated: the route's own auth dependency answers 401
    await auth_functions.authenticate_token(token, db, mode="tenant")  # also scopes ``db``
    for name, raw in wanted.items():
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue  # path type validation produces the 422
        model = _submission_model(request.scope.get("path", "")) if name == "submission_id" else resources[name]
        if db.query(model.id).filter(model.id == value).first() is None:
            raise HTTPException(status_code=404, detail=f"{_LABELS.get(name, 'Resource')} not found")
