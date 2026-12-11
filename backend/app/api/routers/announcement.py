"""Course announcements: posted by the course's teacher (or an admin), read by enrolled students."""
from datetime import datetime
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.core.dependencies import get_db
from app.core.visibility import can_manage_course
from app.models.announcement import Announcement as AnnouncementModel
from app.schemas.pagination import PaginationParams
from app.utils.constant.globals import UserRole

router = APIRouter()


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1, max_length=5000)


class AnnouncementAuthor(BaseModel):
    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None

    class Config:
        from_attributes = True


class AnnouncementOut(BaseModel):
    id: int
    course_id: int
    title: str
    body: str
    created_at: datetime
    author: Optional[AnnouncementAuthor] = None

    class Config:
        from_attributes = True


async def _course_for_reader(db: Session, course_id: int, user):
    """Course the user may read announcements of: admin, its teacher, or an enrolled student."""
    course = await course_functions.get_course_by_id(db, course_id)
    if user.role == UserRole.STUDENT:
        if not course_functions.is_enrolled(db, user.id, course_id):
            raise HTTPException(status_code=403, detail="You are not enrolled in this course")
    elif not can_manage_course(user, course):
        raise HTTPException(status_code=403, detail="Access denied")
    return course


@router.post("/course/{course_id}/", response_model=AnnouncementOut, status_code=201)
async def create_announcement(
    course_id: int,
    body: AnnouncementCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Post an announcement to a course (its teacher or an admin)."""
    course = await course_functions.get_course_by_id(db, course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="Only the course's teacher or an admin can post announcements")

    item = AnnouncementModel(
        course_id=course_id,
        author_id=current_user.id,
        title=body.title.strip(),
        body=body.body.strip(),
    )
    if not item.title or not item.body:
        raise HTTPException(status_code=400, detail="Title and message cannot be empty")
    db.add(item)
    db.commit()
    db.refresh(item)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="ANNOUNCEMENT", resource_id=item.id,
        resource_name=item.title, course_id=course_id,
    )
    return item


@router.get("/course/{course_id}/", response_model=List[AnnouncementOut])
async def list_announcements(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Announcements of a course, newest first (paginated)."""
    await _course_for_reader(db, course_id, current_user)
    skip = (pagination.page - 1) * pagination.size
    return (
        db.query(AnnouncementModel)
        .options(joinedload(AnnouncementModel.author))
        .filter(AnnouncementModel.course_id == course_id)
        .order_by(AnnouncementModel.created_at.desc(), AnnouncementModel.id.desc())
        .offset(skip)
        .limit(pagination.size)
        .all()
    )


@router.delete("/{announcement_id}/")
async def delete_announcement(
    announcement_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete an announcement (the course's teacher or an admin)."""
    item = db.query(AnnouncementModel).filter(AnnouncementModel.id == announcement_id).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    course = await course_functions.get_course_by_id(db, item.course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="Only the course's teacher or an admin can delete announcements")
    course_id, title = item.course_id, item.title
    db.delete(item)
    db.commit()

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="ANNOUNCEMENT", resource_id=announcement_id,
        resource_name=title, course_id=course_id,
    )
    return {"detail": "Announcement deleted"}
