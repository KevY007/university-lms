from typing import Any, Dict

from fastapi import APIRouter

from app.api.routers import auth, user, course, course_upload, assignment, quiz, ai_assistant, handwriting_forensics, files, forensics_settings, chat, course_objective, audit_log, chatroom
from app.api.routers import weekly_roadmap
from app.api.routers import media_comment
from app.api.routers import teacher_review
from app.api.routers import lecture_feedback
from app.api.routers import weekly_feedback as weekly_feedback_router
from app.api.routers import room as room_router

NOT_FOUND_RESPONSE: Dict[int | str, Dict[str, Any]] = {
    404: {"description": "Not found"}
}

router = APIRouter()

router.include_router(
    auth.router,
    prefix="/auth",
    tags=["auth"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    user.router,
    prefix="/users",
    tags=["users"],
    responses={404: {"description": "Not found"}},
)


router.include_router(
    course.router,
    prefix="/courses",
    tags=["courses"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    room_router.router,
    prefix="/rooms",
    tags=["rooms"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    course_upload.router,
    prefix="/course-uploads",
    tags=["course-uploads"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    assignment.router,
    prefix="/assignments",
    tags=["assignments"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    quiz.router,
    prefix="/quizzes",
    tags=["quizzes"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    ai_assistant.router,
    prefix="/ai-assistant",
    tags=["AI Assistant"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    handwriting_forensics.router,
    tags=["handwriting-forensics"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    forensics_settings.router,
    tags=["forensics-settings"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    files.router,
    tags=["files"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    chat.router,
    prefix="/chat",
    tags=["chat"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    course_objective.router,
    tags=["clos"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    audit_log.router,
    prefix="/audit-logs",
    tags=["audit-logs"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    chatroom.router,
    prefix="/chatroom",
    tags=["chatroom"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    weekly_roadmap.router,
    tags=["roadmap"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    media_comment.router,
    tags=["comments"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    teacher_review.router,
    tags=["teacher-reviews"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    lecture_feedback.router,
    tags=["lecture-feedback"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    weekly_feedback_router.router,
    tags=["weekly-feedback"],
    responses=NOT_FOUND_RESPONSE,
)
