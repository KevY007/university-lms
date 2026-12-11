"""Analytics: institution overview (admin), per-course insights (teacher / admin), my progress (student)."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.api.functions import insights as insight_functions
from app.core.dependencies import get_db
from app.core.visibility import can_manage_course
from app.schemas import insights as S
from app.utils.constant.globals import UserRole

router = APIRouter()

RangeKey = Literal["30d", "90d", "term"]


@router.get("/institution", response_model=S.InstitutionInsights)
async def institution_overview(
    range: RangeKey = Query("30d", description="30d, 90d or term (since the current term's first course)"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Whole-institution analytics. Admins only."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only administrators can see institution insights")
    return insight_functions.institution_insights(db, current_user.institution_id, range)


@router.get("/course/{course_id}", response_model=S.CourseInsights)
async def course_overview(
    course_id: int,
    range: RangeKey = Query("30d"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Analytics for one course: the course's teacher or an admin."""
    course = await course_functions.get_course_by_id(db, course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="Only the course's teacher or an admin can see course insights")
    return insight_functions.course_insights(db, course, range)


@router.get("/me", response_model=S.StudentInsights)
async def my_progress(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """A student's own progress, upcoming work and items needing attention."""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Student progress is only available to students")
    return insight_functions.student_insights(db, current_user)
