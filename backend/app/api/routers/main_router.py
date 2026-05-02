from typing import Any, Dict

from fastapi import APIRouter

from app.api.routers import auth, user, course, course_upload, assignment, quiz, ai_assistant, handwriting_forensics, files, forensics_settings, chat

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
