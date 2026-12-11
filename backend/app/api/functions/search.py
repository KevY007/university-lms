"""Global search, narrowed to what the caller may see.

Scoping happens twice: the session is already restricted to the caller's institution
(``app/core/tenancy.py``), and each result type below applies the role rules:

* **Admin**   - every course, member, course material and announcement in the institution.
* **Teacher** - their own courses (plus their materials and announcements), the students
  enrolled in those courses, and the institution's other staff.
* **Student** - courses they are enrolled in or can still register for (active, current term),
  materials and announcements of the courses they are enrolled in, and the teachers of
  those courses. Other students are never searchable.
Staff-only uploads (``access_role`` Faculty/Admin) never show up for students, nor do drafts.
"""
from __future__ import annotations

from typing import List, Optional, Sequence

from sqlalchemy import and_, case, false, func, or_
from sqlalchemy.orm import Session

from app.core.visibility import DRAFT  # noqa: F401  (kept for parity with other visibility-aware modules)
from app.models.announcement import Announcement
from app.models.course import Course
from app.models.course_upload import CourseUpload
from app.models.registered_course import RegisteredCourse
from app.models.semester_config import SemesterConfig
from app.models.user import User
from app.utils.constant.globals import UserRole

TYPES = ("courses", "people", "materials", "announcements")
MIN_QUERY_LENGTH = 2
ROLE_LABEL = {UserRole.ADMIN: "Admin", UserRole.FACULTY: "Teacher", UserRole.STUDENT: "Student"}


def escape_like(term: str) -> str:
    """Make ``%`` ``_`` and the escape character literal inside a LIKE pattern."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _rank(column, term: str):
    """0 exact, 1 prefix, 2 word-start, 3 anywhere (always case-insensitive)."""
    lowered = func.lower(column)
    t = term.lower()
    safe = escape_like(t)
    return case(
        (lowered == t, 0),
        (lowered.like(safe + "%", escape="\\"), 1),
        (lowered.like("% " + safe + "%", escape="\\"), 2),
        else_=3,
    )


def _contains(column, term: str):
    return func.lower(column).like("%" + escape_like(term.lower()) + "%", escape="\\")


def _enrolled_course_ids(db: Session, user_id: int) -> List[int]:
    return [cid for (cid,) in db.query(RegisteredCourse.course_id).filter(RegisteredCourse.user_id == user_id).all()]


def _taught_course_ids(db: Session, user_id: int) -> List[int]:
    return [cid for (cid,) in db.query(Course.id).filter(Course.instructor_id == user_id).all()]


def _result(type_: str, id_: int, title: str, subtitle: Optional[str], href_hint: Optional[str]) -> dict:
    return {"type": type_, "id": id_, "title": title, "subtitle": subtitle, "href_hint": href_hint}


def search(db: Session, user: User, query: str, types: Sequence[str], limit: int) -> List[dict]:
    term = query.strip()
    results: List[dict] = []
    if "courses" in types:
        results += _search_courses(db, user, term, limit)
    if "people" in types:
        results += _search_people(db, user, term, limit)
    if "materials" in types:
        results += _search_materials(db, user, term, limit)
    if "announcements" in types:
        results += _search_announcements(db, user, term, limit)
    return results


def _search_courses(db: Session, user: User, term: str, limit: int) -> List[dict]:
    q = db.query(Course, User).join(User, User.id == Course.instructor_id).filter(_contains(Course.name, term))
    if user.role == UserRole.FACULTY:
        q = q.filter(Course.instructor_id == user.id)
    elif user.role == UserRole.STUDENT:
        enrolled = _enrolled_course_ids(db, user.id) or [-1]
        cfg = db.query(SemesterConfig).first()
        registrable = [Course.is_active.is_(True)]
        if cfg:
            registrable += [Course.semester == cfg.current_semester, Course.year == cfg.current_year]
        q = q.filter(or_(Course.id.in_(enrolled), and_(*registrable)))
    rows = q.order_by(_rank(Course.name, term), Course.name).limit(limit).all()
    enrolled_ids = set(_enrolled_course_ids(db, user.id)) if user.role == UserRole.STUDENT else set()
    out = []
    for course, teacher in rows:
        who = f"{teacher.first_name or ''} {teacher.last_name or ''}".strip() or teacher.email
        sub = f"{who} · {course.semester or ''} {course.year or ''}".strip(" ·")
        if user.role == UserRole.STUDENT and course.id not in enrolled_ids:
            sub += " · open for registration"
        hint = f"/courses/{course.id}" if (user.role != UserRole.STUDENT or course.id in enrolled_ids) else "/dashboard/student/registration"
        out.append(_result("courses", course.id, course.name, sub, hint))
    return out


def _search_people(db: Session, user: User, term: str, limit: int) -> List[dict]:
    full = func.lower(func.coalesce(User.first_name, "") + " " + func.coalesce(User.last_name, ""))
    match = or_(
        full.like("%" + escape_like(term.lower()) + "%", escape="\\"),
        _contains(User.email, term) if user.role == UserRole.ADMIN else false(),
    )
    q = db.query(User).filter(match, User.is_active.is_(True))
    if user.role == UserRole.STUDENT:
        enrolled = _enrolled_course_ids(db, user.id)
        if not enrolled:
            return []
        teacher_ids = [t for (t,) in db.query(Course.instructor_id).filter(Course.id.in_(enrolled)).distinct().all()]
        q = q.filter(User.id.in_(teacher_ids or [-1]))
    elif user.role == UserRole.FACULTY:
        taught = _taught_course_ids(db, user.id) or [-1]
        my_students = db.query(RegisteredCourse.user_id).filter(RegisteredCourse.course_id.in_(taught))
        q = q.filter(or_(User.id.in_(my_students), User.role.in_([UserRole.FACULTY, UserRole.ADMIN])))
    sort_key = _rank(full, term)
    rows = q.order_by(sort_key, User.first_name, User.last_name).limit(limit).all()
    out = []
    for u in rows:
        name = f"{u.first_name or ''} {u.last_name or ''}".strip() or u.email
        subtitle = ROLE_LABEL.get(u.role, str(u.role))
        if user.role == UserRole.ADMIN:
            subtitle += f" · {u.email}"
        hint = "/users" if user.role == UserRole.ADMIN else None
        out.append(_result("people", u.id, name, subtitle, hint))
    return out


def _search_materials(db: Session, user: User, term: str, limit: int) -> List[dict]:
    q = (
        db.query(CourseUpload, Course)
        .join(Course, Course.id == CourseUpload.course_id)
        .filter(CourseUpload.is_course_material.is_(True), _contains(CourseUpload.name, term))
    )
    if user.role == UserRole.FACULTY:
        q = q.filter(Course.instructor_id == user.id)
    elif user.role == UserRole.STUDENT:
        q = q.filter(Course.id.in_(_enrolled_course_ids(db, user.id) or [-1]), CourseUpload.access_role == UserRole.STUDENT)
    rows = q.order_by(_rank(CourseUpload.name, term), CourseUpload.name).limit(limit).all()
    return [
        _result("materials", up.id, up.name, course.name, f"/courses/{course.id}?tab=materials") for up, course in rows
    ]


def _search_announcements(db: Session, user: User, term: str, limit: int) -> List[dict]:
    q = (
        db.query(Announcement, Course)
        .join(Course, Course.id == Announcement.course_id)
        .filter(or_(_contains(Announcement.title, term), _contains(Announcement.body, term)))
    )
    if user.role == UserRole.FACULTY:
        q = q.filter(Course.instructor_id == user.id)
    elif user.role == UserRole.STUDENT:
        q = q.filter(Course.id.in_(_enrolled_course_ids(db, user.id) or [-1]))
    rows = q.order_by(_rank(Announcement.title, term), Announcement.created_at.desc()).limit(limit).all()
    return [
        _result("announcements", a.id, a.title, course.name, f"/courses/{course.id}?tab=overview") for a, course in rows
    ]
