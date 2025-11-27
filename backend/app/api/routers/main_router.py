from typing import Any, Dict

from fastapi import APIRouter

from app.api.routers import auth, user, course, course_upload, assignment, quiz
from app.api.routers import oauth2 as social_auth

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
    social_auth.social_auth_module,
    prefix="/social",
    tags=["social-auth"],
    responses={404: {"description": "Not found"}},
)

