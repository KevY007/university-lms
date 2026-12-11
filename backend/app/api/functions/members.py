"""Institution member management: listing, create/update, guards, invites, CSV import/export.

All functions expect a session already scoped to the caller's institution (the auth
dependency does that), so every query here only ever sees one institution's rows.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Iterator, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.functions import institution as inst_fn
from app.api.functions.auth import hash_password
from app.core.database import Base
from app.core.tenancy import unscoped
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.audit_log import AuditLog
from app.models.course import Course
from app.models.institution import Institution, UserInvite
from app.models.quiz import Quiz, QuizSubmission
from app.models.registered_course import RegisteredCourse
from app.models.user import User
from app.utils.constant.globals import UserRole

MAX_IMPORT_ROWS = 1000
MAX_IMPORT_BYTES = 1_000_000

ROLE_ALIASES = {
    "student": UserRole.STUDENT,
    "faculty": UserRole.FACULTY,
    "teacher": UserRole.FACULTY,
    "admin": UserRole.ADMIN,
    "administrator": UserRole.ADMIN,
}

SORT_COLUMNS = {
    "name": (User.first_name, User.last_name),
    "email": (User.email,),
    "role": (User.role,),
    "created": (User.created_at,),
    "last_login": (User.last_login_at,),
}

# Tables that reference users but are accounting/audit and must not block deletion.
_DELETE_IGNORED_TABLES = {"audit_logs", "ai_usage", "user_invites", "users"}


def parse_role(value: Optional[str], default: UserRole = UserRole.STUDENT) -> UserRole:
    if value is None or str(value).strip() == "":
        return default
    role = ROLE_ALIASES.get(str(value).strip().lower())
    if role is None:
        raise HTTPException(status_code=422, detail=f"Unknown role '{value}'. Use Student, Teacher (Faculty) or Admin.")
    return role


# ── guards ────────────────────────────────────────────────────────────────────

def active_admin_count(db: Session, exclude_user_id: Optional[int] = None) -> int:
    q = db.query(func.count(User.id)).filter(User.role == UserRole.ADMIN, User.is_active.is_(True))
    if exclude_user_id is not None:
        q = q.filter(User.id != exclude_user_id)
    return q.scalar() or 0


def _guard_last_admin(db: Session, target: User, *, losing_admin: bool) -> None:
    if (
        losing_admin
        and target.role == UserRole.ADMIN
        and target.is_active
        and active_admin_count(db, exclude_user_id=target.id) == 0
    ):
        raise HTTPException(
            status_code=409,
            detail="This is the last active administrator. Promote another admin first.",
        )


def get_member(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id, User.is_platform_admin.is_(False)).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# ── list ──────────────────────────────────────────────────────────────────────

def list_members(
    db: Session,
    *,
    search: Optional[str],
    role: Optional[str],
    status: Optional[str],
    sort: str,
    order: str,
    skip: int,
    limit: int,
) -> dict:
    base = db.query(User).filter(User.is_platform_admin.is_(False))
    if search:
        like = f"%{search.strip().lower()}%"
        base = base.filter(
            or_(
                func.lower(User.email).like(like),
                func.lower(func.coalesce(User.first_name, "")).like(like),
                func.lower(func.coalesce(User.last_name, "")).like(like),
                func.lower(func.coalesce(User.first_name, "") + " " + func.coalesce(User.last_name, "")).like(like),
            )
        )
    if role:
        base = base.filter(User.role == parse_role(role))
    if status == "active":
        base = base.filter(User.is_active.is_(True))
    elif status == "inactive":
        base = base.filter(User.is_active.is_(False))
    elif status not in (None, "", "all"):
        raise HTTPException(status_code=422, detail="status must be active, inactive or all")

    total = base.count()
    cols = SORT_COLUMNS.get(sort)
    if cols is None:
        raise HTTPException(status_code=422, detail=f"sort must be one of {', '.join(SORT_COLUMNS)}")
    ordered = [c.desc() if order == "desc" else c.asc() for c in cols] + [User.id.asc()]
    items = base.order_by(*ordered).offset(skip).limit(limit).all()

    everyone = db.query(User).filter(User.is_platform_admin.is_(False))
    return {
        "items": items,
        "total": total,
        "active_count": everyone.filter(User.is_active.is_(True)).count(),
        "inactive_count": everyone.filter(User.is_active.is_(False)).count(),
    }


# ── create / update ───────────────────────────────────────────────────────────

def _institution(db: Session, actor: User) -> Institution:
    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == actor.institution_id).first()
    if inst is None:
        raise HTTPException(status_code=403, detail="No institution")
    return inst


def create_member(
    db: Session,
    actor: User,
    *,
    email: str,
    first_name: Optional[str],
    last_name: Optional[str],
    role: UserRole,
    password: Optional[str],
) -> tuple[User, Optional[str]]:
    """Create a member. Without a password a one-time temporary one is generated and the user
    must change it at first login."""
    email = inst_fn.validate_email(email)
    inst = _institution(db, actor)
    inst_fn.ensure_user_capacity(db, inst)
    with unscoped(db):
        exists = db.query(User.id).filter(func.lower(User.email) == email).first()
    if exists:
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    temp = None
    if password is None or password == "":
        temp = inst_fn.generate_temp_password()
        password = temp
    else:
        inst_fn.validate_password(password)
    user = User(
        institution_id=actor.institution_id,
        email=email,
        password=hash_password(password),
        first_name=(first_name or None),
        last_name=(last_name or None),
        role=role,
        is_active=True,
        must_change_password=temp is not None,
        password_changed_at=None if temp else datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, temp


def update_member(
    db: Session,
    actor: User,
    target: User,
    *,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    role: Optional[UserRole] = None,
    is_active: Optional[bool] = None,
    fields_set: Optional[set] = None,
) -> User:
    fields_set = fields_set or set()
    if target.id == actor.id:
        if role is not None and role != target.role:
            raise HTTPException(status_code=409, detail="You cannot change your own role.")
        if is_active is False:
            raise HTTPException(status_code=409, detail="You cannot deactivate your own account.")
    if role is not None and role != target.role:
        _guard_last_admin(db, target, losing_admin=role != UserRole.ADMIN)
        target.role = role
    if is_active is not None and is_active != target.is_active:
        if is_active is False:
            _guard_last_admin(db, target, losing_admin=True)
        target.is_active = is_active
    if "first_name" in fields_set:
        target.first_name = first_name or None
    if "last_name" in fields_set:
        target.last_name = last_name or None
    db.commit()
    db.refresh(target)
    return target


def reset_password(db: Session, target: User) -> str:
    temp = inst_fn.generate_temp_password()
    target.password = hash_password(temp)
    target.must_change_password = True
    target.password_changed_at = None
    db.commit()
    return temp


def _referencing_tables() -> list[tuple[str, str]]:
    refs = []
    for table in Base.metadata.sorted_tables:
        if table.name in _DELETE_IGNORED_TABLES:
            continue
        for col in table.c:
            for fk in col.foreign_keys:
                if fk.column.table.name == "users" and fk.column.name == "id":
                    refs.append((table.name, col.name))
    return refs


def has_dependent_data(db: Session, user_id: int) -> list[str]:
    """Names of tables holding rows that reference this user."""
    found = []
    for table_name, col_name in _referencing_tables():
        table = Base.metadata.tables[table_name]
        count = db.execute(
            table.select().with_only_columns(func.count()).where(table.c[col_name] == user_id)
        ).scalar()
        if count:
            found.append(table_name)
    return sorted(set(found))


def delete_member(db: Session, actor: User, target: User) -> None:
    if target.id == actor.id:
        raise HTTPException(status_code=409, detail="You cannot delete your own account.")
    _guard_last_admin(db, target, losing_admin=True)
    blockers = has_dependent_data(db, target.id)
    if blockers:
        raise HTTPException(
            status_code=409,
            detail="This user has course data (" + ", ".join(blockers) + "). Deactivate the account instead of deleting it.",
        )
    db.delete(target)
    db.commit()


# ── invites ───────────────────────────────────────────────────────────────────

def invite_status(invite: UserInvite) -> str:
    if invite.accepted_at:
        return "accepted"
    if invite.revoked_at:
        return "revoked"
    expires = invite.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return "expired" if expires < datetime.now(timezone.utc) else "pending"


def invite_out(invite: UserInvite) -> dict:
    return {
        "id": invite.id,
        "email": invite.email,
        "role": invite.role,
        "first_name": invite.first_name,
        "last_name": invite.last_name,
        "expires_at": invite.expires_at,
        "accepted_at": invite.accepted_at,
        "revoked_at": invite.revoked_at,
        "created_at": invite.created_at,
        "status": invite_status(invite),
    }


# ── CSV import ────────────────────────────────────────────────────────────────

def _split_courses(value: str) -> list[str]:
    for sep in (";", "|"):
        if sep in value:
            return [p.strip() for p in value.split(sep) if p.strip()]
    return [value.strip()] if value.strip() else []


def import_members(db: Session, actor: User, raw: bytes, dry_run: bool) -> dict:
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV file is too large (limit 1 MB).")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="CSV must be UTF-8 encoded.")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="The CSV file is empty.")
    headers = {h.strip().lower().replace(" ", "_"): h for h in reader.fieldnames if h}
    if "email" not in headers:
        raise HTTPException(status_code=422, detail="The CSV needs an 'email' column.")
    rows = list(reader)
    if len(rows) > MAX_IMPORT_ROWS:
        raise HTTPException(status_code=413, detail=f"At most {MAX_IMPORT_ROWS} rows per import.")

    inst = _institution(db, actor)
    courses_by_name = {c.name.strip().lower(): c for c in db.query(Course).all()}
    courses_by_id = {c.id: c for c in courses_by_name.values()}
    with unscoped(db):
        existing_emails = {e.lower() for (e,) in db.query(User.email).all()}
        total_users = db.query(func.count(User.id)).filter(User.institution_id == inst.id).scalar() or 0
    seen: set[str] = set()
    capacity_left = None if inst.max_users is None else inst.max_users - total_users

    def cell(row: dict, key: str) -> str:
        return (row.get(headers.get(key, ""), "") or "").strip() if key in headers else ""

    results, created, skipped, errors = [], 0, 0, 0
    for index, row in enumerate(rows, start=2):  # row 1 is the header
        errs: list[str] = []
        email_raw = cell(row, "email")
        email = None
        try:
            email = inst_fn.validate_email(email_raw)
        except HTTPException:
            errs.append("Invalid email address.")
        role = UserRole.STUDENT
        try:
            role = parse_role(cell(row, "role"))
        except HTTPException as exc:
            errs.append(exc.detail)
        password = cell(row, "password") or None
        if password:
            try:
                inst_fn.validate_password(password)
            except HTTPException as exc:
                errs.append(exc.detail)
        if email and (email in existing_emails or email in seen):
            results.append({"row": index, "email": email, "status": "skipped", "errors": ["Email already exists."], "enrolled": []})
            skipped += 1
            continue
        wanted_courses = _split_courses(cell(row, "courses") or cell(row, "course"))
        resolved: list[Course] = []
        for ref in wanted_courses:
            course = courses_by_id.get(int(ref)) if ref.isdigit() and int(ref) in courses_by_id else courses_by_name.get(ref.lower())
            if course is None:
                errs.append(f"Course '{ref}' not found.")
            else:
                resolved.append(course)
        if not errs and capacity_left is not None and capacity_left <= 0:
            errs.append(f"Institution user limit ({inst.max_users}) reached.")
        if errs or email is None:
            results.append({"row": index, "email": email or email_raw or None, "status": "error", "errors": errs, "enrolled": []})
            errors += 1
            continue
        seen.add(email)
        temp = None
        enrolled: list[str] = []
        if not dry_run:
            temp = None if password else inst_fn.generate_temp_password()
            user = User(
                institution_id=actor.institution_id,
                email=email,
                password=hash_password(password or temp),
                first_name=cell(row, "first_name") or None,
                last_name=cell(row, "last_name") or None,
                role=role,
                is_active=True,
                must_change_password=temp is not None,
            )
            db.add(user)
            db.flush()
            for course in resolved:
                db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
                enrolled.append(course.name)
        else:
            enrolled = [c.name for c in resolved]
        if capacity_left is not None:
            capacity_left -= 1
        created += 1
        results.append({"row": index, "email": email, "status": "created", "errors": [], "enrolled": enrolled, "temporary_password": temp})
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {
        "dry_run": dry_run,
        "total_rows": len(rows),
        "created": created,
        "skipped": skipped,
        "errors": errors,
        "rows": results,
    }


# ── CSV export (formula-injection safe) ───────────────────────────────────────

def csv_safe(value) -> str:
    """Neutralise spreadsheet formulas (CWE-1236): cells starting with = + - @ tab or CR."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _csv_stream(header: list[str], rows: Iterator[list]) -> Iterator[str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    yield buf.getvalue()
    for row in rows:
        buf.seek(0)
        buf.truncate(0)
        writer.writerow([csv_safe(v) for v in row])
        yield buf.getvalue()


def export_users(db: Session) -> Iterator[str]:
    def rows():
        for u in db.query(User).filter(User.is_platform_admin.is_(False)).order_by(User.id).yield_per(500):
            yield [u.id, u.email, u.first_name, u.last_name, u.role.value if u.role else "", "active" if u.is_active else "inactive", u.created_at, u.last_login_at]
    return _csv_stream(["id", "email", "first_name", "last_name", "role", "status", "created_at", "last_login_at"], rows())


def export_enrolments(db: Session) -> Iterator[str]:
    def rows():
        q = (
            db.query(RegisteredCourse, User, Course)
            .join(User, User.id == RegisteredCourse.user_id)
            .join(Course, Course.id == RegisteredCourse.course_id)
            .order_by(Course.name, User.email)
        )
        for reg, user, course in q.yield_per(500):
            yield [course.id, course.name, course.semester, course.year, user.id, user.email, user.first_name, user.last_name, reg.created_at]
    return _csv_stream(["course_id", "course", "semester", "year", "user_id", "email", "first_name", "last_name", "enrolled_at"], rows())


def export_grades(db: Session) -> Iterator[str]:
    def rows():
        q = (
            db.query(AssignmentSubmission, Assignment, User, Course)
            .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
            .join(User, User.id == AssignmentSubmission.student_id)
            .join(Course, Course.id == Assignment.course_id)
            .order_by(Course.name, Assignment.title, User.email)
        )
        for sub, asg, user, course in q.yield_per(500):
            yield [course.name, "assignment", asg.title, user.email, sub.grade, asg.total_marks, sub.graded_at, getattr(asg, "status", "")]
        q = (
            db.query(QuizSubmission, Quiz, User, Course)
            .join(Quiz, Quiz.id == QuizSubmission.quiz_id)
            .join(User, User.id == QuizSubmission.student_id)
            .join(Course, Course.id == Quiz.course_id)
            .order_by(Course.name, Quiz.title, User.email)
        )
        for sub, quiz, user, course in q.yield_per(500):
            yield [course.name, "quiz", quiz.title, user.email, sub.total_score, quiz.total_marks, getattr(sub, "submitted_at", None), getattr(quiz, "status", "")]
    return _csv_stream(["course", "type", "title", "student_email", "score", "total_marks", "graded_or_submitted_at", "assessment_status"], rows())


def export_audit(db: Session) -> Iterator[str]:
    def rows():
        for log in db.query(AuditLog).order_by(AuditLog.id.desc()).yield_per(500):
            yield [log.created_at, log.user_email, log.user_role, log.action, log.resource_type, log.resource_name, json.dumps(log.details) if log.details else ""]
    return _csv_stream(["created_at", "user_email", "user_role", "action", "resource_type", "resource_name", "details"], rows())
