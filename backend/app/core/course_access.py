"""Who may touch a course's data, *inside* an institution.

Tenancy (app/core/tenancy.py) already guarantees that nobody sees another institution's rows.
This module answers the next question: within one institution, which members belong to a course.

* **Admin**: every course of their institution.
* **Teacher** (role ``Faculty``): only the courses they teach (``Course.instructor_id``).
* **Student**: only the courses they are enrolled in (``RegisteredCourse``). Read-only pages for
  assessments and materials also accept the existing "timeline" rule (a student enrolled in one
  section of a course may read the other current-term sections of the same name).

Handlers should call these helpers instead of writing their own ``instructor_id`` / enrolment
queries, so the rule lives in one place. The course *catalogue* (names, schedule, seats, teacher)
is deliberately not gated here: students browse it to register.
"""
from __future__ import annotations

from typing import List, Optional, Set, Union

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.visibility import can_manage_course
from app.models.course import Course
from app.models.registered_course import RegisteredCourse
from app.utils.constant.globals import UserRole

NOT_ENROLLED = "You are not enrolled in this course"
NOT_YOUR_COURSE = "You can only do this for your own courses"

CourseRef = Union[int, Course]


# ── courses ────────────────────────────────────────────────────────────────────

def get_course_or_404(db: Session, course_id: int) -> Course:
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


def _course(db: Session, course: CourseRef) -> Course:
    return course if isinstance(course, Course) else get_course_or_404(db, course)


def is_enrolled(db: Session, user_id: int, course_id: int) -> bool:
    return (
        db.query(RegisteredCourse.id)
        .filter(RegisteredCourse.user_id == user_id, RegisteredCourse.course_id == course_id)
        .first()
        is not None
    )


def is_course_teacher(user, course: Course) -> bool:
    return user.role == UserRole.FACULTY and course.instructor_id == user.id


def is_course_manager(user, course: Course) -> bool:
    """Admin, or the teacher of this course (same rule as ``visibility.can_manage_course``)."""
    return can_manage_course(user, course)


def is_course_member(db: Session, user, course: CourseRef, *, timeline: bool = False) -> bool:
    """Admin, the course's teacher, or an enrolled student.

    ``timeline=True`` additionally lets a student read a current-term section of a course they are
    enrolled in under the same name (used by the read-only assessment and material pages)."""
    course = _course(db, course)
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.FACULTY:
        return course.instructor_id == user.id
    if user.role != UserRole.STUDENT:
        return False
    if is_enrolled(db, user.id, course.id):
        return True
    if timeline:
        from app.api.functions import course as course_functions  # lazy: avoids an import cycle

        return bool(course_functions.can_view_course_timeline(db, user.id, course))
    return False


def require_course_member(
    db: Session, user, course: CourseRef, *, timeline: bool = False, detail: Optional[str] = None
) -> Course:
    """Return the course, or raise 404 (no such course in this institution) / 403 (not a member)."""
    course = _course(db, course)
    if not is_course_member(db, user, course, timeline=timeline):
        if user.role == UserRole.FACULTY:
            raise HTTPException(status_code=403, detail=detail or NOT_YOUR_COURSE)
        raise HTTPException(status_code=403, detail=detail or NOT_ENROLLED)
    return course


def require_course_manager(db: Session, user, course: CourseRef, *, detail: Optional[str] = None) -> Course:
    """Admin or the course's own teacher; everyone else gets 403."""
    course = _course(db, course)
    if not is_course_manager(user, course):
        raise HTTPException(status_code=403, detail=detail or NOT_YOUR_COURSE)
    return course


def taught_course_ids(db: Session, teacher_id: int) -> List[int]:
    return [cid for (cid,) in db.query(Course.id).filter(Course.instructor_id == teacher_id).all()]


def enrolled_course_ids(db: Session, user_id: int) -> List[int]:
    return [cid for (cid,) in db.query(RegisteredCourse.course_id).filter(RegisteredCourse.user_id == user_id).all()]


# ── people ─────────────────────────────────────────────────────────────────────

def teaches_student(db: Session, teacher_id: int, student_id: int) -> bool:
    """True when ``student_id`` is enrolled in at least one course ``teacher_id`` teaches."""
    return (
        db.query(RegisteredCourse.id)
        .join(Course, Course.id == RegisteredCourse.course_id)
        .filter(Course.instructor_id == teacher_id, RegisteredCourse.user_id == student_id)
        .first()
        is not None
    )


def can_access_student(db: Session, user, student_id: int) -> bool:
    """That student, a teacher who teaches them (they are enrolled in one of the teacher's courses), or an admin."""
    if user.role == UserRole.ADMIN or (user.role == UserRole.STUDENT and user.id == student_id):
        return True
    return user.role == UserRole.FACULTY and teaches_student(db, user.id, student_id)


def require_student_access(db: Session, user, student_id: int) -> None:
    """Who may read a student's handwriting enrolment: that student, their teachers, or an admin.

    Answers 404 when the person is not reachable, so ids do not reveal who is enrolled elsewhere."""
    if not can_access_student(db, user, student_id):
        raise HTTPException(status_code=404, detail="Student not found")


# ── uploads (files) ────────────────────────────────────────────────────────────

class UploadContext:
    """What the files of one course are used for, loaded once so list endpoints stay at a few queries.

    A student's own submission file must stay private to them (and the staff); a chat attachment is
    shared with the classmates in that chatroom; the teacher's material and assignment sheets are
    shared with everyone enrolled."""

    def __init__(self, db: Session, course_id: int):
        from app.models.assignment import Assignment, AssignmentSubmission
        from app.models.chatroom import ChatRoomMessage
        from app.models.course_upload import CourseUpload
        from app.models.user import User

        self.course_id = course_id
        self.submission_upload_ids: Set[int] = {
            uid
            for (uid,) in db.query(AssignmentSubmission.upload_id)
            .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
            .filter(Assignment.course_id == course_id)
            .all()
            if uid
        }
        self.assignment_file_ids: Set[int] = {
            uid
            for (uid,) in db.query(Assignment.assignment_file_id)
            .filter(Assignment.course_id == course_id, Assignment.assignment_file_id.isnot(None))
            .all()
        }
        self.chat_upload_ids: Set[int] = {
            uid
            for (uid,) in db.query(ChatRoomMessage.upload_id)
            .filter(ChatRoomMessage.course_id == course_id, ChatRoomMessage.upload_id.isnot(None))
            .all()
        }
        # ids of teachers/admins who uploaded something to this course (their shared files are visible)
        self.staff_uploader_ids: Set[int] = {
            uid
            for (uid,) in db.query(CourseUpload.uploader_id)
            .join(User, User.id == CourseUpload.uploader_id)
            .filter(CourseUpload.course_id == course_id, User.role.in_([UserRole.FACULTY, UserRole.ADMIN]))
            .distinct()
            .all()
        }


def _student_may_open(upload, user, ctx: UploadContext, *, member: bool, enrolled: bool) -> bool:
    """The student-side rule, with membership already worked out by the caller."""
    if upload.uploader_id == user.id:
        return enrolled
    if not member:
        return False
    if upload.access_role in (UserRole.FACULTY, UserRole.ADMIN):
        return False
    if upload.is_course_material:
        return True
    if upload.id in ctx.assignment_file_ids:
        return True
    if upload.id in ctx.chat_upload_ids:
        return enrolled
    if upload.id in ctx.submission_upload_ids:
        return False
    return upload.uploader_id in ctx.staff_uploader_ids


def can_view_upload(db: Session, user, upload, course: Optional[Course] = None, ctx: Optional[UploadContext] = None) -> bool:
    """May ``user`` open/download ``upload``? Admin and the course's teacher: yes. Student: only if
    enrolled (or timeline-visible) and the file is theirs, course material, an assignment sheet, a
    chat attachment, or something staff shared with students; never another student's submission."""
    course = course or get_course_or_404(db, upload.course_id)
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.FACULTY:
        return course.instructor_id == user.id
    if user.role != UserRole.STUDENT:
        return False
    enrolled = is_enrolled(db, user.id, course.id)
    member = enrolled or is_course_member(db, user, course, timeline=True)
    if not member:
        return False
    return _student_may_open(upload, user, ctx or UploadContext(db, course.id), member=member, enrolled=enrolled)


def require_upload_access(db: Session, user, upload, *, status_code: int = 404, detail: str = "File not found") -> Course:
    """Return the upload's course, or refuse. Defaults to 404 (upload ids are not public the way
    course ids are, so the answer should not confirm the file exists)."""
    course = get_course_or_404(db, upload.course_id)
    if not can_view_upload(db, user, upload, course):
        raise HTTPException(status_code=status_code, detail=detail)
    return course


def visible_uploads(db: Session, user, course: Course, uploads: list) -> list:
    """Filter a course's uploads down to what ``user`` may see (membership and file usage are
    resolved once for the whole list, so this stays at a handful of queries however many files)."""
    if user.role == UserRole.ADMIN or is_course_teacher(user, course):
        return list(uploads)
    if user.role != UserRole.STUDENT:
        return []
    enrolled = is_enrolled(db, user.id, course.id)
    member = enrolled or is_course_member(db, user, course, timeline=True)
    if not member:
        return []
    ctx = UploadContext(db, course.id)
    return [u for u in uploads if _student_may_open(u, user, ctx, member=member, enrolled=enrolled)]


# ── stored files (the /api/files route) ────────────────────────────────────────

def can_read_stored_key(db: Session, user, key: str) -> bool:
    """May ``user`` fetch the stored object ``key`` (already known to belong to their institution)?

    * handwriting baselines: the student, their teachers, an admin;
    * the institution logo: any member;
    * anything recorded as a course upload: the same rule as the upload endpoints;
    * any other key: admins only (default deny).
    """
    from app.models.course_upload import CourseUpload

    normalized = (key or "").replace("\\", "/").lstrip("/")
    if normalized.startswith("data/"):
        normalized = normalized[len("data/"):]
    parts = normalized.split("/")
    if parts and parts[0].startswith("i") and parts[0][1:].isdigit():
        parts = parts[1:]
    if parts and parts[0] in ("handwriting_baselines", "preprocessed_baselines"):
        return len(parts) >= 2 and parts[1].isdigit() and can_access_student(db, user, int(parts[1]))
    if parts and parts[0] == "branding":
        return True
    upload = db.query(CourseUpload).filter(CourseUpload.location.in_({normalized, f"data/{normalized}"})).first()
    if upload is not None:
        return can_view_upload(db, user, upload)
    return user.role == UserRole.ADMIN
