"""Room registry: CRUD, availability lookup, and occupancy reporting.

Rooms are admin-managed. Course schedules reference rooms via
CourseSchedule.room_id, with the slot's room_number string mirroring
Room.name so the string-based clash check and legacy readers keep working.
Bookings are matched by room_id OR case-insensitive name so schedules created
before the registry (room_id NULL) still count as occupancy.
"""

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.functions.course import (
    _parse_time_range,
    _times_overlap,
    _sync_legacy_schedule_fields,
    _course_day_slots,
    get_or_create_semester_config,
    ALLOWED_DAYS,
)
from app.models.course import Course as CourseModel, CourseSchedule
from app.models.room import Room as RoomModel
from app.schemas.room import RoomCreate, RoomUpdate

# Campus operating window used for free-window/utilization math.
CAMPUS_DAY_START = 8 * 60      # 08:00
CAMPUS_DAY_END = 21 * 60       # 21:00
CAMPUS_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

ROOM_TYPES = {"classroom", "lab", "auditorium", "other"}


def _fmt_minutes(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _fmt_range(start: int, end: int) -> str:
    return f"{_fmt_minutes(start)}-{_fmt_minutes(end)}"


def _resolve_term(db: Session, semester: str | None, year: int | None) -> tuple[str, int]:
    if semester and year:
        return semester, year
    config = get_or_create_semester_config(db)
    return semester or config.current_semester, year or config.current_year


def _room_bookings_query(db: Session, room: RoomModel, semester: str, year: int):
    """Schedule rows occupying this room in a term (active courses only).

    Matches by FK or by case-insensitive name so pre-registry rows count.
    """
    return (
        db.query(CourseSchedule)
        .join(CourseModel, CourseSchedule.course_id == CourseModel.id)
        .options(joinedload(CourseSchedule.course).joinedload(CourseModel.instructor))
        .filter(
            CourseModel.semester == semester,
            CourseModel.year == year,
            CourseModel.is_active == True,  # noqa: E712
            or_(
                CourseSchedule.room_id == room.id,
                func.lower(CourseSchedule.room_number) == room.name.strip().lower(),
            ),
        )
    )


# ── CRUD ────────────────────────────────────────────────────────────────────

def _get_room_or_404(db: Session, room_id: int) -> RoomModel:
    room = db.query(RoomModel).filter(RoomModel.id == room_id).first()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return room


def _validate_room_type(room_type: str | None) -> None:
    if room_type is not None and room_type not in ROOM_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid room_type '{room_type}' (allowed: {', '.join(sorted(ROOM_TYPES))})",
        )


def create_room(db: Session, payload: RoomCreate) -> RoomModel:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Room name cannot be empty")
    _validate_room_type(payload.room_type)
    existing = db.query(RoomModel).filter(func.lower(RoomModel.name) == name.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"A room named '{existing.name}' already exists")
    room = RoomModel(
        name=name,
        building=(payload.building or None),
        capacity=payload.capacity,
        room_type=payload.room_type or "classroom",
        notes=(payload.notes or None),
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


def update_room(db: Session, room_id: int, payload: RoomUpdate) -> RoomModel:
    room = _get_room_or_404(db, room_id)
    data = payload.model_dump(exclude_unset=True)
    _validate_room_type(data.get("room_type"))

    new_name = data.get("name")
    if new_name is not None:
        new_name = new_name.strip()
        if not new_name:
            raise HTTPException(status_code=400, detail="Room name cannot be empty")
        dup = (
            db.query(RoomModel)
            .filter(func.lower(RoomModel.name) == new_name.lower(), RoomModel.id != room.id)
            .first()
        )
        if dup:
            raise HTTPException(status_code=409, detail=f"A room named '{dup.name}' already exists")
        data["name"] = new_name

    old_name = room.name
    for key, value in data.items():
        setattr(room, key, value)

    # Rename cascade: keep the mirrored room_number strings (and each affected
    # course's legacy summary columns) in sync with the registry name.
    if new_name is not None and new_name != old_name:
        linked = db.query(CourseSchedule).filter(CourseSchedule.room_id == room.id).all()
        touched_courses: set[int] = set()
        for slot in linked:
            slot.room_number = new_name
            touched_courses.add(slot.course_id)
        for cid in touched_courses:
            course = db.query(CourseModel).options(joinedload(CourseModel.schedules)).filter(CourseModel.id == cid).first()
            if course:
                norm = [
                    {"day": s.day, "room_number": s.room_number, "schedule_time": s.schedule_time}
                    for s in course.schedules
                ]
                _sync_legacy_schedule_fields(course, norm)

    db.commit()
    db.refresh(room)
    return room


def delete_room(db: Session, room_id: int) -> None:
    room = _get_room_or_404(db, room_id)
    in_use = db.query(CourseSchedule).filter(CourseSchedule.room_id == room.id).count()
    if in_use:
        raise HTTPException(
            status_code=409,
            detail=f"Room '{room.name}' is referenced by {in_use} schedule slot(s). "
            f"Reassign those courses or deactivate the room instead.",
        )
    db.delete(room)
    db.commit()


def list_rooms(db: Session, semester: str | None, year: int | None, include_inactive: bool) -> dict:
    semester, year = _resolve_term(db, semester, year)
    q = db.query(RoomModel)
    if not include_inactive:
        q = q.filter(RoomModel.is_active == True)  # noqa: E712
    rooms = q.order_by(RoomModel.name).all()

    items = []
    for room in rooms:
        count = _room_bookings_query(db, room, semester, year).count()
        setattr(room, "bookings_count", count)
        items.append(room)
    return {"items": items, "total": len(items), "semester": semester, "year": year}


# ── Availability ────────────────────────────────────────────────────────────

def available_rooms(
    db: Session,
    day: str,
    schedule_time: str,
    semester: str | None,
    year: int | None,
    exclude_course_id: int | None = None,
) -> dict:
    """Active rooms with no overlapping booking on `day` × `schedule_time`.

    exclude_course_id ignores that course's own slots (course edit flow).
    """
    day = (day or "").strip()
    if day not in ALLOWED_DAYS:
        raise HTTPException(status_code=400, detail=f"Invalid day: '{day}'")
    tr = _parse_time_range(schedule_time or "")
    if not tr:
        raise HTTPException(status_code=400, detail=f"Invalid time: '{schedule_time}' (expected HH:MM-HH:MM)")
    if tr[0] >= tr[1]:
        raise HTTPException(status_code=400, detail="Invalid time: end must be after start")
    semester, year = _resolve_term(db, semester, year)

    rooms = (
        db.query(RoomModel)
        .filter(RoomModel.is_active == True)  # noqa: E712
        .order_by(RoomModel.name)
        .all()
    )

    free: list[RoomModel] = []
    for room in rooms:
        q = _room_bookings_query(db, room, semester, year).filter(CourseSchedule.day == day)
        if exclude_course_id is not None:
            q = q.filter(CourseSchedule.course_id != exclude_course_id)
        busy = False
        for slot in q.all():
            s_tr = _parse_time_range(slot.schedule_time or "")
            if s_tr and _times_overlap(tr, s_tr):
                busy = True
                break
        if not busy:
            free.append(room)

    return {
        "items": free,
        "day": day,
        "schedule_time": schedule_time,
        "semester": semester,
        "year": year,
        "message": None if free else f"No room available for {day} {schedule_time} in {semester} {year}",
    }


# ── Occupancy ───────────────────────────────────────────────────────────────

def room_occupancy(db: Session, room_id: int, semester: str | None, year: int | None) -> dict:
    room = _get_room_or_404(db, room_id)
    semester, year = _resolve_term(db, semester, year)
    slots = _room_bookings_query(db, room, semester, year).all()

    by_day: dict[str, list] = {d: [] for d in CAMPUS_DAYS}
    booked_minutes = 0
    total = 0
    for slot in slots:
        tr = _parse_time_range(slot.schedule_time or "")
        if not tr:
            continue
        day = slot.day if slot.day in by_day else None
        entry = {
            "day": slot.day,
            "schedule_time": slot.schedule_time,
            "course_id": slot.course_id,
            "course_name": slot.course.name if slot.course else f"course {slot.course_id}",
            "instructor_name": (
                f"{slot.course.instructor.first_name or ''} {slot.course.instructor.last_name or ''}".strip()
                or slot.course.instructor.email
            )
            if slot.course and slot.course.instructor
            else None,
            "semester": semester,
            "year": year,
            "_tr": tr,
        }
        total += 1
        booked_minutes += max(0, min(tr[1], CAMPUS_DAY_END) - max(tr[0], CAMPUS_DAY_START))
        if day:
            by_day[day].append(entry)

    days_payload = []
    for d in CAMPUS_DAYS:
        entries = sorted(by_day[d], key=lambda e: e["_tr"][0])
        # Free windows: campus day minus merged bookings.
        merged: list[list[int]] = []
        for e in entries:
            s, en = max(e["_tr"][0], CAMPUS_DAY_START), min(e["_tr"][1], CAMPUS_DAY_END)
            if s >= en:
                continue
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], en)
            else:
                merged.append([s, en])
        free_windows = []
        cursor = CAMPUS_DAY_START
        for s, en in merged:
            if s > cursor:
                free_windows.append(_fmt_range(cursor, s))
            cursor = max(cursor, en)
        if cursor < CAMPUS_DAY_END:
            free_windows.append(_fmt_range(cursor, CAMPUS_DAY_END))
        days_payload.append(
            {
                "day": d,
                "bookings": [{k: v for k, v in e.items() if k != "_tr"} for e in entries],
                "free_windows": free_windows,
            }
        )

    week_minutes = len(CAMPUS_DAYS) * (CAMPUS_DAY_END - CAMPUS_DAY_START)
    return {
        "room": room,
        "semester": semester,
        "year": year,
        "days": days_payload,
        "total_bookings": total,
        "utilization_percent": round(100.0 * booked_minutes / week_minutes, 1) if week_minutes else 0.0,
    }
