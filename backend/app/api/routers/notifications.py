"""In-app notifications: a derived feed plus a per-user read marker."""
from datetime import datetime
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import notifications as notification_functions
from app.core.dependencies import get_db

router = APIRouter()


class NotificationOut(BaseModel):
    id: str
    kind: str
    title: str
    body: str
    course_id: Optional[int] = None
    href_hint: Optional[str] = None
    created_at: datetime
    unread: bool


class NotificationsResponse(BaseModel):
    items: List[NotificationOut]
    unread: int
    seen_at: Optional[datetime] = None


class UnreadCount(BaseModel):
    unread: int


class SeenResponse(BaseModel):
    seen_at: datetime
    unread: int


@router.get("", response_model=NotificationsResponse)
async def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    feed = notification_functions.build_feed(db, current_user, notification_functions.MAX_ITEMS)
    return NotificationsResponse(
        items=feed[:limit],
        unread=sum(1 for i in feed if i["unread"]),
        seen_at=current_user.notifications_seen_at,
    )


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    return UnreadCount(unread=notification_functions.unread_count(db, current_user))


@router.post("/seen", response_model=SeenResponse)
async def mark_seen(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    stamp = notification_functions.mark_seen(db, current_user)
    return SeenResponse(seen_at=stamp, unread=0)
