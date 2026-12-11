from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.core.path_guard import tenant_path_guard

from app.api.routers import auth, user, course, course_upload, assignment, quiz, ai_assistant, handwriting_forensics, files, forensics_settings, chat, course_objective, audit_log, chatroom
from app.api.routers import weekly_roadmap
from app.api.routers import media_comment
from app.api.routers import teacher_review
from app.api.routers import lecture_feedback
from app.api.routers import weekly_feedback as weekly_feedback_router
from app.api.routers import room as room_router
from app.api.routers import announcement as announcement_router
from app.api.routers import institution as institution_router
from app.api.routers import platform as platform_router
from app.api.routers import public as public_router
from app.api.routers import insights as insights_router
from app.api.routers import search as search_router
from app.api.routers import notifications as notifications_router

NOT_FOUND_RESPONSE: Dict[int | str, Dict[str, Any]] = {
    404: {"description": "Not found"}
}

router = APIRouter(dependencies=[Depends(tenant_path_guard)])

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


router.include_router(
    announcement_router.router,
    prefix="/announcements",
    tags=["announcements"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    institution_router.router,
    prefix="/institution",
    tags=["institution"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    platform_router.router,
    prefix="/platform",
    tags=["platform"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    public_router.router,
    prefix="/public",
    tags=["public"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    insights_router.router,
    prefix="/insights",
    tags=["insights"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    search_router.router,
    prefix="/search",
    tags=["search"],
    responses=NOT_FOUND_RESPONSE,
)


router.include_router(
    notifications_router.router,
    prefix="/notifications",
    tags=["notifications"],
    responses=NOT_FOUND_RESPONSE,
)
