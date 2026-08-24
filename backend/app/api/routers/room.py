from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import room as room_functions
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.room import (
    AvailableRoomsResponse,
    Room,
    RoomCreate,
    RoomOccupancy,
    RoomUpdate,
    RoomsResponse,
)
from app.schemas.user import User
from app.utils.constant.globals import UserRole

router = APIRouter()

_admin_only = Depends(RoleChecker([UserRole.ADMIN]))


@router.get("/", response_model=RoomsResponse)
async def list_rooms(
    semester: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    """Room registry with per-room booking counts for the term (defaults to the
    current semester). Any authenticated user can read; only admins see
    inactive rooms via include_inactive."""
    if current_user.role != UserRole.ADMIN:
        include_inactive = False
    return room_functions.list_rooms(db, semester, year, include_inactive)


@router.get("/available/", response_model=AvailableRoomsResponse)
async def get_available_rooms(
    day: str = Query(..., description="Mon..Sun"),
    schedule_time: str = Query(..., description="HH:MM-HH:MM"),
    semester: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    exclude_course_id: Optional[int] = Query(None, description="Ignore this course's own bookings (edit flow)"),
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    """Active rooms free for one day+time slot. Empty items + message when
    nothing is available."""
    return room_functions.available_rooms(db, day, schedule_time, semester, year, exclude_course_id)


@router.get("/{room_id}/occupancy/", response_model=RoomOccupancy)
async def get_room_occupancy(
    room_id: int,
    semester: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    """Week grid for one room: per-day bookings (course + instructor + time),
    free windows within the campus day, and utilization percent."""
    return room_functions.room_occupancy(db, room_id, semester, year)


@router.get("/{room_id}/", response_model=Room)
async def get_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    return room_functions._get_room_or_404(db, room_id)


@router.post("/", response_model=Room, dependencies=[_admin_only])
async def create_room(
    payload: RoomCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    room = room_functions.create_room(db, payload)
    from app.utils.audit import log_audit

    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="ROOM", resource_id=room.id, resource_name=room.name,
        details={"building": room.building, "capacity": room.capacity, "room_type": room.room_type},
    )
    return room


@router.patch("/{room_id}/", response_model=Room, dependencies=[_admin_only])
async def update_room(
    room_id: int,
    payload: RoomUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    room = room_functions.update_room(db, room_id, payload)
    from app.utils.audit import log_audit

    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPDATE", resource_type="ROOM", resource_id=room.id, resource_name=room.name,
        details=payload.model_dump(exclude_unset=True),
    )
    return room


@router.delete("/{room_id}/", dependencies=[_admin_only])
async def delete_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    room = room_functions._get_room_or_404(db, room_id)
    name = room.name
    room_functions.delete_room(db, room_id)
    from app.utils.audit import log_audit

    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="ROOM", resource_id=room_id, resource_name=name,
        details={},
    )
    return {"msg": f"Room '{name}' deleted"}
