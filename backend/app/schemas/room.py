from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class RoomBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    building: Optional[str] = None
    capacity: Optional[int] = Field(None, ge=1)
    room_type: str = "classroom"  # classroom | lab | auditorium | other
    notes: Optional[str] = None


class RoomCreate(RoomBase):
    pass


class RoomUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    building: Optional[str] = None
    capacity: Optional[int] = Field(None, ge=1)
    room_type: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class Room(RoomBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RoomWithUsage(Room):
    """Room + how many schedule slots reference it in the selected semester."""
    bookings_count: int = 0


class RoomsResponse(BaseModel):
    items: List[RoomWithUsage]
    total: int
    semester: Optional[str] = None
    year: Optional[int] = None


class OccupancyEntry(BaseModel):
    day: str
    schedule_time: str
    course_id: int
    course_name: str
    instructor_name: Optional[str] = None
    semester: Optional[str] = None
    year: Optional[int] = None


class DayOccupancy(BaseModel):
    day: str
    bookings: List[OccupancyEntry]
    free_windows: List[str]  # "HH:MM-HH:MM" gaps within the campus day


class RoomOccupancy(BaseModel):
    room: Room
    semester: Optional[str] = None
    year: Optional[int] = None
    days: List[DayOccupancy]
    total_bookings: int
    utilization_percent: float  # booked minutes / campus-day minutes across the week


class AvailableRoom(Room):
    pass


class AvailableRoomsResponse(BaseModel):
    items: List[AvailableRoom]
    day: str
    schedule_time: str
    semester: str
    year: int
    message: Optional[str] = None  # set when no room is free for the slot
