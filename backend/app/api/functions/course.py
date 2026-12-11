import json
import threading
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import func

# Serialises the check-then-insert window so concurrent registrations can't
# both pass the seat check before either commits.
_seat_lock = threading.Lock()

from app.models.course import Course as CourseModel
from app.models.registered_course import RegisteredCourse as RegisteredCourseModel
from app.models.user import User as UserModel
from app.models.semester_config import SemesterConfig
from app.schemas.course import CourseCreate, CourseUpdate, RegisteredCourseCreate


# ── Semester Config ────────────────────────────────────────────────

def get_or_create_semester_config(db: Session) -> SemesterConfig:
    """Get current semester config, create default if not exists.
    
    Semester logic:
    - Sept start to Jan end: Fall
    - Feb start to May end: Spring
    - June to August end: Summer
    """
    config = db.query(SemesterConfig).first()
    
    # Calculate current semester and year based on today's date
    now = datetime.now()
    month = now.month
    year = now.year
    
    if month == 1 or month >= 9:
        current_semester = "Fall"
    elif 2 <= month <= 5:
        current_semester = "Spring"
    else:
        current_semester = "Summer"

    if not config:
        config = SemesterConfig(current_semester=current_semester, current_year=year)
        db.add(config)
        try:
            db.commit()
        except IntegrityError:
            # Another request created this institution's row first (one row per institution is
            # enforced by a unique constraint): use theirs.
            db.rollback()
            config = db.query(SemesterConfig).first()
            if config is None:
                raise
        else:
            db.refresh(config)
    return config


def advance_semester(db: Session) -> dict:
    """Advance to next semester. Deactivate all current-semester courses."""
    config = get_or_create_semester_config(db)
    old_sem = config.current_semester
    old_year = config.current_year
    
    # Deactivate all courses in current semester
    deactivated = (
        db.query(CourseModel)
        .filter(
            CourseModel.semester == old_sem,
            CourseModel.year == old_year,
            CourseModel.is_active == True,
        )
        .update({"is_active": False})
    )
    
    # Advance
    new_sem, new_year = config.get_next_semester()
    config.current_semester = new_sem
    config.current_year = new_year
    db.commit()
    
    return {
        "previous_semester": old_sem,
        "previous_year": old_year,
        "new_semester": new_sem,
        "new_year": new_year,
        "courses_deactivated": deactivated,
    }

def toggle_self_registration(db: Session, target_state: bool | None = None) -> SemesterConfig:
    config = get_or_create_semester_config(db)
    if target_state is not None:
        config.is_self_registration_open = target_state
    else:
        config.is_self_registration_open = not config.is_self_registration_open
    db.commit()
    return config

def get_unique_semesters(db: Session) -> list[dict]:
    results = (
        db.query(CourseModel.semester, CourseModel.year)
        .distinct()
        .order_by(CourseModel.year.desc(), CourseModel.semester.desc())
        .all()
    )
    return [{"semester": r.semester, "year": r.year} for r in results if r.semester and r.year]


# ── Helper: enrolled count ─────────────────────────────────────────

def _get_enrolled_count(db: Session, course_id: int) -> int:
    return (
        db.query(RegisteredCourseModel)
        .filter(RegisteredCourseModel.course_id == course_id)
        .count()
    )


def _attach_enrolled_counts(db: Session, courses: list) -> list:
    """Attach enrolled_count to each course object for serialization."""
    for course in courses:
        course.enrolled_count = _get_enrolled_count(db, course.id)
    return courses


# ── Course CRUD ─────────────────────────────────────────────────────

async def get_course_by_id(db: Session, course_id: int):
    db_course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if db_course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return db_course


async def get_course_with_instructor(db: Session, course_id: int):
    db_course = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor))
        .filter(CourseModel.id == course_id)
        .first()
    )
    if db_course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    db_course.enrolled_count = _get_enrolled_count(db, db_course.id)
    return db_course


def create_course(db: Session, course: CourseCreate):
    instructor = db.query(UserModel).filter(UserModel.id == course.instructor_id).first()
    if instructor is None:
        raise HTTPException(status_code=404, detail="Instructor not found")
    
    # Default semester to current if not provided
    semester = course.semester
    year = course.year
    if not semester or not year:
        config = get_or_create_semester_config(db)
        semester = semester or config.current_semester
        year = year or config.current_year
    
    # Normalize + validate the per-day schedule (falls back to legacy fields),
    # then resolve rooms against the admin-managed registry.
    norm_slots = _slots_from_course_create(course)
    resolve_slot_rooms(db, norm_slots)

    # Clash detection before inserting (per-day: room + instructor).
    check_schedule_clash(
        db,
        semester=semester,
        year=year,
        slots=norm_slots,
        instructor_id=course.instructor_id,
    )

    new_course = CourseModel(
        name=course.name,
        instructor_id=course.instructor_id,
        semester=semester,
        year=year,
        max_seats=course.max_seats,
        prerequisite_names=course.prerequisite_names,
        meeting_url=course.meeting_url,
    )
    # Persist per-day rows + sync legacy summary columns.
    apply_course_schedules(db, new_course, norm_slots)
    db.add(new_course)
    db.commit()
    db.refresh(new_course)
    return new_course


def get_all_courses(db: Session, skip: int, limit: int):
    return db.query(CourseModel).offset(skip).limit(limit).all()


def get_all_courses_with_instructor(db: Session, skip: int, limit: int):
    total = db.query(CourseModel).count()
    active_count = db.query(CourseModel).filter(CourseModel.is_active == True).count()
    inactive_count = db.query(CourseModel).filter(CourseModel.is_active == False).count()
    
    courses = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor), selectinload(CourseModel.schedules))
        .offset(skip)
        .limit(limit)
        .all()
    )
    _attach_enrolled_counts(db, courses)

    return {
        "items": courses,
        "total": total,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }


def get_current_semester_courses_with_instructor(db: Session, skip: int, limit: int):
    """Get only active courses in the current semester (for students)."""
    config = get_or_create_semester_config(db)
    
    query = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor), selectinload(CourseModel.schedules))
        .filter(
            CourseModel.is_active == True,
            CourseModel.semester == config.current_semester,
            CourseModel.year == config.current_year,
        )
    )
    
    total = query.count()
    courses = query.offset(skip).limit(limit).all()
    _attach_enrolled_counts(db, courses)
    
    return {
        "items": courses,
        "total": total,
        "active_count": total,
        "inactive_count": 0,
    }


async def update_course(db: Session, course_id: int, course: CourseUpdate):
    db_course = await get_course_by_id(db, course_id)

    if course.instructor_id is not None:
        instructor = db.query(UserModel).filter(UserModel.id == course.instructor_id).first()
        if instructor is None:
            raise HTTPException(status_code=404, detail="Instructor not found")

    updated_data = course.model_dump(exclude_unset=True)
    schedules_provided = "schedules" in updated_data
    incoming_schedules = updated_data.pop("schedules", None)
    # Apply scalar fields (name, instructor, semester, legacy schedule fields, etc.)
    for key, value in updated_data.items():
        setattr(db_course, key, value)

    # Determine the effective per-day schedule after this update:
    #  - schedules explicitly provided → use them
    #  - else if legacy schedule fields were touched → re-derive from them
    #  - else keep the course's existing per-day rows
    if schedules_provided:
        norm_slots = validate_and_normalize_slots(incoming_schedules or [])
        resolve_slot_rooms(db, norm_slots)
    elif "schedule_days" in updated_data or "schedule_time" in updated_data or "room_number" in updated_data:
        norm_slots = _slots_from_course_create(db_course)
        resolve_slot_rooms(db, norm_slots)
    else:
        # Unchanged schedule: rebuild slot dicts from the existing rows
        # (check_schedule_clash expects dicts, not _course_day_slots tuples).
        # No room re-resolution here — the rows are already canonical, and a
        # room deactivated after booking must not break unrelated updates.
        norm_slots = [
            {
                "day": s.day,
                "room_id": s.room_id,
                "room_number": s.room_number,
                "schedule_time": s.schedule_time,
            }
            for s in (db_course.schedules or [])
        ]

    # Clash check using merged state (after applying updates)
    check_schedule_clash(
        db,
        semester=db_course.semester,
        year=db_course.year,
        slots=norm_slots,
        instructor_id=db_course.instructor_id,
        exclude_course_id=course_id,
    )

    # Persist schedule rows only when the schedule actually changed.
    if schedules_provided or "schedule_days" in updated_data or "schedule_time" in updated_data or "room_number" in updated_data:
        apply_course_schedules(db, db_course, norm_slots)

    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    return db_course


async def delete_course(db: Session, course_id: int):
    db_course = await get_course_by_id(db, course_id)
    db_course.is_active = False
    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    return {"msg": f"Course '{db_course.name}' deleted successfully"}


def get_courses_by_instructor(db: Session, instructor_id: int, skip: int, limit: int):
    return (
        db.query(CourseModel)
        .filter(CourseModel.instructor_id == instructor_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_courses_by_name(db: Session, course_name: str):
    """Get all courses (any semester) matching a course name — for history feature."""
    return (
        db.query(CourseModel)
        .options(joinedload(CourseModel.instructor))
        .filter(func.lower(CourseModel.name) == func.lower(course_name))
        .order_by(CourseModel.year.desc(), CourseModel.semester.desc())
        .all()
    )


# ── Schedule Clash Detection (per-day) ─────────────────────────────

# Weekdays a class can be scheduled on. Keep in sync with the frontend WEEK_DAYS.
ALLOWED_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _parse_time_range(schedule_time: str) -> tuple[int, int] | None:
    """Parse "HH:MM-HH:MM" → (start_minutes, end_minutes). None if unparseable."""
    try:
        parts = schedule_time.strip().split("-")
        if len(parts) != 2:
            return None
        start_h, start_m = map(int, parts[0].strip().split(":"))
        end_h, end_m = map(int, parts[1].strip().split(":"))
        for h, m in ((start_h, start_m), (end_h, end_m)):
            if not (0 <= h <= 23 and 0 <= m <= 59):
                return None
        return (start_h * 60 + start_m, end_h * 60 + end_m)
    except Exception:
        return None


def _parse_days(schedule_days: str) -> set[str]:
    """Parse JSON day string e.g. '["Mon","Wed"]' → {"Mon","Wed"}."""
    try:
        days = json.loads(schedule_days)
        return {d.strip() for d in days if isinstance(d, str)}
    except Exception:
        return set()


def _times_overlap(r1: tuple[int, int], r2: tuple[int, int]) -> bool:
    """True if two [start, end) ranges overlap. Adjacent slots do NOT clash."""
    return r1[0] < r2[1] and r2[0] < r1[1]


def _course_day_slots(c: CourseModel) -> list[tuple[str, str | None, tuple[int, int]]]:
    """Normalize a course's schedule to [(day, room, (start_min, end_min))].

    Prefers the per-day `schedules` rows (source of truth); falls back to the
    legacy schedule_days × schedule_time columns for courses not yet re-saved.
    """
    out: list[tuple[str, str | None, tuple[int, int]]] = []
    slots = list(getattr(c, "schedules", None) or [])
    if slots:
        for s in slots:
            tr = _parse_time_range(s.schedule_time or "")
            if s.day and tr:
                out.append((s.day.strip(), s.room_number, tr))
        return out
    # Legacy fallback: expand days × single time range.
    if c.schedule_days and c.schedule_time:
        tr = _parse_time_range(c.schedule_time)
        if tr:
            for d in _parse_days(c.schedule_days):
                out.append((d, c.room_number, tr))
    return out


def validate_and_normalize_slots(slots_input) -> list[dict]:
    """Validate incoming schedule slots → list of {day, room_number, schedule_time}.

    Rules: 1-6 slots, one per weekday (no duplicate days), valid day, valid
    "HH:MM-HH:MM" range with end after start. Raises HTTP 400 on any violation.
    """
    norm: list[dict] = []
    seen_days: set[str] = set()
    for s in slots_input:
        if isinstance(s, dict):
            day = (s.get("day") or "").strip()
            room = s.get("room_number")
            time = (s.get("schedule_time") or "").strip()
        else:
            day = (getattr(s, "day", "") or "").strip()
            room = getattr(s, "room_number", None)
            time = (getattr(s, "schedule_time", "") or "").strip()
        room_id = s.get("room_id") if isinstance(s, dict) else getattr(s, "room_id", None)
        if day not in ALLOWED_DAYS:
            raise HTTPException(status_code=400, detail=f"Invalid schedule day: '{day}'")
        if day in seen_days:
            raise HTTPException(status_code=400, detail=f"Duplicate day in schedule: '{day}' (one session per day)")
        tr = _parse_time_range(time)
        if not tr:
            raise HTTPException(status_code=400, detail=f"Invalid time for {day}: '{time}' (expected HH:MM-HH:MM)")
        if tr[0] >= tr[1]:
            raise HTTPException(status_code=400, detail=f"Invalid time for {day}: end must be after start")
        seen_days.add(day)
        norm.append({
            "day": day,
            "room_id": (int(room_id) if room_id is not None else None),
            "room_number": (room.strip() if isinstance(room, str) and room.strip() else None),
            "schedule_time": time,
        })
    if len(norm) > len(ALLOWED_DAYS):
        raise HTTPException(status_code=400, detail="Too many schedule days")
    return norm


def resolve_slot_rooms(db: Session, norm_slots: list[dict]) -> None:
    """Resolve each slot's room against the admin-managed registry (in place).

    Rooms are registry-only: a slot may omit the room entirely, but any room
    it names MUST be a registered, active room.
    - room_id given → must exist and be active; room_number is set to the
      registry name (kept in sync for legacy readers + the clash check).
    - room_number given → linked to the matching registry room
      (case-insensitive, name canonicalized). No match → 400; a match on a
      deactivated room → 400.
    """
    from app.models.room import Room as RoomModel

    for s in norm_slots:
        rid = s.get("room_id")
        if rid is not None:
            room = db.query(RoomModel).filter(RoomModel.id == rid).first()
            if room is None:
                raise HTTPException(status_code=404, detail=f"Room id {rid} not found in the room registry")
            if not room.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"Room '{room.name}' is deactivated and cannot be scheduled ({s['day']})",
                )
            s["room_number"] = room.name
        elif s.get("room_number"):
            room = (
                db.query(RoomModel)
                .filter(func.lower(RoomModel.name) == s["room_number"].strip().lower())
                .first()
            )
            if room is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Room '{s['room_number']}' is not in the room registry — "
                    f"create it in Room Management first ({s['day']})",
                )
            if not room.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"Room '{room.name}' is deactivated and cannot be scheduled ({s['day']})",
                )
            s["room_id"] = room.id
            s["room_number"] = room.name


def _sync_legacy_schedule_fields(course: CourseModel, norm_slots: list[dict]) -> None:
    """Keep the legacy denormalized columns in sync from per-day slots so
    backward-compatible readers (admin panel, audit, old clients) still work."""
    if not norm_slots:
        course.schedule_days = None
        course.room_number = None
        course.schedule_time = None
        return
    course.schedule_days = json.dumps([s["day"] for s in norm_slots])
    rooms = {s["room_number"] for s in norm_slots if s["room_number"]}
    times = {s["schedule_time"] for s in norm_slots}
    course.room_number = (rooms.pop() if len(rooms) == 1 else (norm_slots[0]["room_number"] if rooms else None))
    course.schedule_time = (times.pop() if len(times) == 1 else norm_slots[0]["schedule_time"])


def apply_course_schedules(db: Session, course: CourseModel, norm_slots: list[dict]) -> None:
    """Replace a course's per-day schedule rows and sync legacy columns."""
    from app.models.course import CourseSchedule
    course.schedules = [
        CourseSchedule(
            day=s["day"],
            room_id=s.get("room_id"),
            room_number=s["room_number"],
            schedule_time=s["schedule_time"],
        )
        for s in norm_slots
    ]
    _sync_legacy_schedule_fields(course, norm_slots)


def _slots_from_course_create(course) -> list[dict]:
    """Derive normalized slots for a create/update payload.

    Prefers the explicit per-day `schedules`; falls back to legacy
    schedule_days × schedule_time so older API clients keep working.
    """
    if getattr(course, "schedules", None):
        return validate_and_normalize_slots(course.schedules)
    # Legacy payload → synthesize one slot per listed day with the single time.
    days = _parse_days(course.schedule_days) if getattr(course, "schedule_days", None) else set()
    time = (getattr(course, "schedule_time", None) or "").strip()
    if days and time:
        return validate_and_normalize_slots(
            [{"day": d, "room_number": getattr(course, "room_number", None), "schedule_time": time} for d in days]
        )
    return []


def check_schedule_clash(
    db: Session,
    semester: str,
    year: int,
    slots: list[dict],
    instructor_id: int,
    exclude_course_id: int | None = None,
) -> None:
    """
    Raise HTTP 400 if any day's room or instructor is double-booked in the same
    semester. Per-day: two courses only clash on a day they SHARE with overlapping
    time. Checks room double-booking and instructor double-booking.
    """
    if not slots:
        return

    query = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.schedules))
        .filter(CourseModel.semester == semester, CourseModel.year == year)
    )
    if exclude_course_id is not None:
        query = query.filter(CourseModel.id != exclude_course_id)

    for c in query.all():
        c_slots = _course_day_slots(c)
        if not c_slots:
            continue
        for (c_day, c_room, c_time) in c_slots:
            for ns in slots:
                if ns["day"] != c_day:
                    continue
                n_time = _parse_time_range(ns["schedule_time"])
                if not n_time or not _times_overlap(n_time, c_time):
                    continue
                n_room = ns.get("room_number")
                if n_room and c_room and n_room.strip().lower() == c_room.strip().lower():
                    raise HTTPException(
                        status_code=400,
                        detail=f"Room clash: '{n_room}' is already booked for '{c.name}' on {c_day} at {c.schedule_time or _fmt(c_time)} ({semester} {year})",
                    )
                if instructor_id == c.instructor_id:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Instructor clash: instructor already teaches '{c.name}' on {c_day} at {_fmt(c_time)} ({semester} {year})",
                    )


def _fmt(tr: tuple[int, int]) -> str:
    return f"{tr[0] // 60:02d}:{tr[0] % 60:02d}-{tr[1] // 60:02d}:{tr[1] % 60:02d}"


def check_student_schedule_clash(db: Session, user_id: int, new_course: CourseModel) -> None:
    """Raise HTTP 400 if the student's enrolled courses clash with new_course on
    any shared day + overlapping time (per-day aware)."""
    if not new_course.semester or not new_course.year:
        return
    new_slots = _course_day_slots(new_course)
    if not new_slots:
        return

    existing_courses = (
        db.query(CourseModel)
        .options(joinedload(CourseModel.schedules))
        .join(RegisteredCourseModel, RegisteredCourseModel.course_id == CourseModel.id)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            CourseModel.semester == new_course.semester,
            CourseModel.year == new_course.year,
            CourseModel.id != new_course.id,
        )
        .all()
    )

    for c in existing_courses:
        for (c_day, _c_room, c_time) in _course_day_slots(c):
            for (n_day, _n_room, n_time) in new_slots:
                if n_day == c_day and _times_overlap(n_time, c_time):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Schedule clash: '{new_course.name}' conflicts with your enrolled course '{c.name}' on {c_day} at {_fmt(c_time)}",
                    )


# ── Registration / Enrollment ──────────────────────────────────────

def _check_seats(db: Session, course: CourseModel):
    """Raise 400 if course is full. max_seats=0 means no seats available."""
    enrolled = _get_enrolled_count(db, course.id)
    if course.max_seats is not None and enrolled >= course.max_seats:
        raise HTTPException(
            status_code=400,
            detail=f"Course is full ({enrolled}/{course.max_seats} seats taken)"
        )


def _check_prerequisites(db: Session, user_id: int, course: CourseModel):
    """Raise 400 if student hasn't completed prerequisites (by course name match)."""
    if not course.prerequisite_names:
        return  # No prereqs
    
    prereq_list = [name.strip().lower() for name in course.prerequisite_names.split(",") if name.strip()]
    if not prereq_list:
        return
    
    # Get all course names student has been registered for (in past/inactive courses)
    student_courses = (
        db.query(CourseModel.name)
        .join(RegisteredCourseModel, RegisteredCourseModel.course_id == CourseModel.id)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            CourseModel.is_active == False,  # Only completed (inactive) courses count
        )
        .all()
    )
    completed_names = {c.name.strip().lower() for c in student_courses}
    
    missing = [p for p in prereq_list if p not in completed_names]
    if missing:
        missing_display = ", ".join(missing)
        raise HTTPException(
            status_code=400,
            detail=f"Prerequisites not met. You must complete: {missing_display}"
        )

def is_enrolled(db: Session, user_id: int, course_id: int) -> bool:
    return db.query(RegisteredCourseModel).filter(
        RegisteredCourseModel.user_id == user_id,
        RegisteredCourseModel.course_id == course_id,
    ).first() is not None

def can_view_course_timeline(db: Session, user_id: int, target_course: CourseModel) -> bool:
    """True if enrolled, OR if the target is in the current semester and they're enrolled in another section of the same course."""
    if is_enrolled(db, user_id, target_course.id):
        return True
    
    config = get_or_create_semester_config(db)
    if target_course.semester == config.current_semester and target_course.year == config.current_year:
        # Check if they are enrolled in any course with the exact same name
        other_enrolled = (
            db.query(CourseModel.id)
            .join(RegisteredCourseModel)
            .filter(
                RegisteredCourseModel.user_id == user_id,
                func.lower(CourseModel.name) == func.lower(target_course.name)
            )
            .first()
        )
        if other_enrolled:
            return True
    
    return False


async def get_registered_course_by_id(db: Session, registration_id: int):
    db_registration = (
        db.query(RegisteredCourseModel)
        .filter(RegisteredCourseModel.id == registration_id)
        .first()
    )
    if db_registration is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    return db_registration


def create_registered_course(db: Session, registration: RegisteredCourseCreate):
    user = db.query(UserModel).filter(UserModel.id == registration.user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    
    course = db.query(CourseModel).filter(CourseModel.id == registration.course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    existing_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == registration.user_id,
            RegisteredCourseModel.course_id == registration.course_id,
        )
        .first()
    )
    if existing_registration:
        raise HTTPException(status_code=400, detail="User is already registered for this course")
    
    # Check seats
    _check_seats(db, course)
    
    new_registration = RegisteredCourseModel(
        user_id=registration.user_id,
        course_id=registration.course_id,
    )
    db.add(new_registration)
    db.commit()
    db.refresh(new_registration)
    return new_registration


def self_register_for_course(db: Session, user_id: int, course_id: int):
    """Student self-enrollment — checks the registration window, seats + prerequisites."""
    config = get_or_create_semester_config(db)
    if not config.is_self_registration_open:
        raise HTTPException(
            status_code=403,
            detail="Self-registration is currently closed for this semester",
        )

    user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    if not course.is_active:
        raise HTTPException(status_code=400, detail="Course is not active")
    
    # Check already enrolled
    existing = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            RegisteredCourseModel.course_id == course_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Already enrolled in this course")

    # Check prerequisites and schedule outside the lock (read-only, no race risk)
    _check_prerequisites(db, user_id, course)
    check_student_schedule_clash(db, user_id, course)

    # Lock so seat check + insert is atomic (prevents TOCTOU race)
    with _seat_lock:
        _check_seats(db, course)
        new_registration = RegisteredCourseModel(
            user_id=user_id,
            course_id=course_id,
        )
        db.add(new_registration)
        db.commit()
        db.refresh(new_registration)
    return new_registration

def get_registered_courses_by_user(db: Session, user_id: int, skip: int, limit: int):
    registrations = (
        db.query(RegisteredCourseModel)
        .options(
            joinedload(RegisteredCourseModel.course).joinedload(CourseModel.instructor)
        )
        .filter(RegisteredCourseModel.user_id == user_id)
        .offset(skip)
        .limit(limit)
        .all()
    )
    # Attach enrolled counts to nested course objects
    courses = [r.course for r in registrations if r.course]
    _attach_enrolled_counts(db, courses)
    return registrations


def get_registered_courses_by_course(db: Session, course_id: int, skip: int, limit: int):
    return (
        db.query(RegisteredCourseModel)
        .options(joinedload(RegisteredCourseModel.user))
        .filter(RegisteredCourseModel.course_id == course_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


async def delete_registered_course(db: Session, registration_id: int):
    db_registration = await get_registered_course_by_id(db, registration_id)
    db.delete(db_registration)
    db.commit()
    return {"msg": "Course registration deleted successfully"}


async def unregister_user_from_course(db: Session, user_id: int, course_id: int):
    db_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            RegisteredCourseModel.course_id == course_id,
        )
        .first()
    )
    if db_registration is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    
    db.delete(db_registration)
    db.commit()
    return {"msg": "Successfully unregistered from course"}


async def enroll_user_to_course(db: Session, user_id: int, course_id: int):
    user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    existing_registration = (
        db.query(RegisteredCourseModel)
        .filter(
            RegisteredCourseModel.user_id == user_id,
            RegisteredCourseModel.course_id == course_id,
        )
        .first()
    )
    
    if existing_registration:
        raise HTTPException(status_code=400, detail="User is already enrolled in this course")
    
    # Check seats
    _check_seats(db, course)
    
    new_registration = RegisteredCourseModel(
        user_id=user_id,
        course_id=course_id,
    )
    db.add(new_registration)
    db.commit()
    db.refresh(new_registration)
    return {"msg": "User successfully enrolled in course", "registration": new_registration}


def get_all_registered_courses_with_details(db: Session, skip: int, limit: int):
    total = db.query(RegisteredCourseModel).count()
    
    active_count = (
        db.query(RegisteredCourseModel)
        .join(CourseModel)
        .filter(CourseModel.is_active == True)
        .count()
    )
    inactive_count = (
        db.query(RegisteredCourseModel)
        .join(CourseModel)
        .filter(CourseModel.is_active == False)
        .count()
    )
    
    registrations = (
        db.query(RegisteredCourseModel)
        .options(
            joinedload(RegisteredCourseModel.user),
            joinedload(RegisteredCourseModel.course).joinedload(CourseModel.instructor)
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    # Attach enrolled counts to nested course objects
    courses = [r.course for r in registrations if r.course]
    _attach_enrolled_counts(db, courses)
    
    return {
        "items": registrations,
        "total": total,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }
