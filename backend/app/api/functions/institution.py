"""Institution services shared by the platform console, signup, and institution admin APIs."""
from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.api.functions.auth import hash_password
from app.core.database import Base
from app.core.addons import normalize_addons
from app.core.tenancy import unscoped
from app.models.audit_log import AuditLog
from app.models.course import Course
from app.models.course_upload import CourseUpload
from app.models.institution import AiUsage, Institution, PlatformSetting, UserInvite
from app.models.user import User
from app.utils.constant.globals import UserRole

logger = logging.getLogger(__name__)

RESERVED_SLUGS = {
    "platform", "admin", "api", "www", "public", "login", "auth", "app", "static", "docs",
    "institution", "institutions", "signup", "register", "support", "help", "status",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
INVITE_DAYS = 7


# ── validation helpers ────────────────────────────────────────────────────────

def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email(email: str) -> str:
    email = normalize_email(email)
    if not EMAIL_RE.match(email) or len(email) > 255:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    return email


def validate_password(password: str, *, current: Optional[str] = None) -> None:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=422, detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if current is not None and password == current:
        raise HTTPException(status_code=422, detail="The new password must be different from the current one.")


def generate_temp_password() -> str:
    """Readable one-time password that satisfies the policy."""
    return secrets.token_urlsafe(9)


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug[:50] or "institution"


def unique_slug(db: Session, wanted: str) -> str:
    base = slugify(wanted)
    if base in RESERVED_SLUGS:
        base = f"{base}-school"
    candidate, n = base, 1
    with unscoped(db):
        while db.query(Institution.id).filter(Institution.slug == candidate).first():
            n += 1
            candidate = f"{base}-{n}"
    return candidate


def validate_slug(slug: str) -> str:
    slug = (slug or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", slug):
        raise HTTPException(status_code=422, detail="Slug may contain lowercase letters, numbers and hyphens only.")
    if slug in RESERVED_SLUGS:
        raise HTTPException(status_code=422, detail="That slug is reserved.")
    return slug


# ── platform settings ─────────────────────────────────────────────────────────

def _env_bool(name: str) -> Optional[bool]:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def signup_default() -> bool:
    explicit = _env_bool("ALLOW_INSTITUTION_SIGNUP")
    if explicit is not None:
        return explicit
    return os.getenv("ENVIRONMENT", "development").lower() != "production"


def get_setting(db: Session, key: str) -> Optional[str]:
    row = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
    return row.value if row else None


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(PlatformSetting(key=key, value=value))
    db.commit()


def signup_enabled(db: Session) -> bool:
    stored = get_setting(db, "signup_enabled")
    if stored is None:
        return signup_default()
    return stored.lower() == "true"


# ── institution lifecycle ─────────────────────────────────────────────────────

def create_institution(
    db: Session,
    *,
    name: str,
    slug: Optional[str] = None,
    contact_email: Optional[str] = None,
    timezone_name: str = "UTC",
    plan: str = "free",
    max_users: Optional[int] = None,
    ai_enabled: bool = True,
    ai_daily_quota: Optional[int] = None,
    addons: Optional[list] = None,
) -> Institution:
    name = (name or "").strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Institution name is required.")
    chosen = validate_slug(slug) if slug else unique_slug(db, name)
    with unscoped(db):
        if db.query(Institution.id).filter(Institution.slug == chosen).first():
            raise HTTPException(status_code=409, detail="That slug is already taken.")
        inst = Institution(
            name=name,
            slug=chosen,
            contact_email=contact_email,
            timezone=timezone_name or "UTC",
            plan=plan,
            max_users=max_users,
            ai_enabled=ai_enabled,
            ai_daily_quota=ai_daily_quota,
            addons=normalize_addons(addons) if addons else [],
        )
        db.add(inst)
        db.flush()
    return inst


def create_first_admin(
    db: Session,
    institution: Institution,
    *,
    email: str,
    first_name: Optional[str],
    last_name: Optional[str],
    password: Optional[str] = None,
) -> tuple[User, Optional[str]]:
    """Create the institution's first Admin. Returns ``(user, temp_password)``; the temp
    password is only set when no password was supplied (the admin must change it)."""
    email = validate_email(email)
    temp: Optional[str] = None
    if password is None:
        temp = generate_temp_password()
        password = temp
    else:
        validate_password(password)
    with unscoped(db):
        if db.query(User.id).filter(func.lower(User.email) == email).first():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        admin = User(
            institution_id=institution.id,
            email=email,
            password=hash_password(password),
            first_name=(first_name or None),
            last_name=(last_name or None),
            role=UserRole.ADMIN,
            is_active=True,
            must_change_password=temp is not None,
            password_changed_at=datetime.now(timezone.utc) if temp is None else None,
        )
        db.add(admin)
        db.flush()
    return admin, temp


def purge_institution(db: Session, institution_id: int) -> dict:
    """Delete every row an institution owns (child tables first) and its stored files.

    Done table by table rather than relying on database cascades so it behaves the same on
    every backend. Returns row counts per table."""
    from app.core.storage import get_storage

    counts: dict[str, int] = {}
    with unscoped(db):
        # file keys must be read before the rows disappear
        upload_rows = db.query(CourseUpload.id, CourseUpload.location).filter(
            CourseUpload.institution_id == institution_id
        ).all()
        upload_ids = [uid for uid, _ in upload_rows]
        keys = [loc for _, loc in upload_rows if loc]
        inst = db.query(Institution).filter(Institution.id == institution_id).first()
        logo_key = inst.logo_key if inst else None
        for table in reversed(Base.metadata.sorted_tables):
            if table.name in {"institutions", "platform_settings"} or "institution_id" not in table.c:
                continue
            result = db.execute(delete(table).where(table.c.institution_id == institution_id))
            counts[table.name] = result.rowcount or 0
        db.execute(delete(Institution).where(Institution.id == institution_id))
        db.commit()
    from app.utils.embedding_store import delete_embeddings

    for uid in upload_ids:
        delete_embeddings(uid)
    storage = get_storage()
    for key in keys + ([logo_key] if logo_key else []):
        try:
            storage.delete(key)
        except Exception as exc:  # file cleanup is best-effort once the rows are gone
            logger.warning("Failed to delete stored file %s: %s", key, exc)
    try:
        storage.delete_prefix(f"i{institution_id}/")
    except Exception as exc:
        logger.warning("Failed to delete storage prefix for institution %s: %s", institution_id, exc)
    return counts


# ── invites ───────────────────────────────────────────────────────────────────

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_invite(
    db: Session,
    *,
    institution_id: int,
    email: str,
    role: str,
    first_name: Optional[str],
    last_name: Optional[str],
    created_by: Optional[int],
) -> tuple[UserInvite, str]:
    token = secrets.token_urlsafe(32)
    invite = UserInvite(
        institution_id=institution_id,
        email=validate_email(email),
        role=role,
        first_name=first_name,
        last_name=last_name,
        token_hash=hash_token(token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS),
        created_by=created_by,
    )
    db.add(invite)
    db.flush()
    return invite, token


# ── limits & usage ────────────────────────────────────────────────────────────

def ensure_user_capacity(db: Session, institution: Institution, adding: int = 1) -> None:
    if institution.max_users is None:
        return
    with unscoped(db):
        current = db.query(func.count(User.id)).filter(User.institution_id == institution.id).scalar() or 0
    if current + adding > institution.max_users:
        raise HTTPException(
            status_code=409,
            detail=f"This institution has reached its limit of {institution.max_users} users.",
        )


def utc_day_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def ai_calls_since(db: Session, institution_id: int, since: datetime) -> int:
    with unscoped(db):
        return (
            db.query(func.count(AiUsage.id))
            .filter(AiUsage.institution_id == institution_id, AiUsage.created_at >= since)
            .scalar()
            or 0
        )


def storage_bytes(db: Session, institution_id: int) -> Optional[int]:
    """Best-effort size of an institution's uploads (sums the files the provider can size)."""
    from app.core.storage import LocalStorageProvider, get_storage

    storage = get_storage()
    if not isinstance(storage, LocalStorageProvider):
        # Sizing remote objects means downloading them; report "unknown" instead of doing that.
        return None  # type: ignore[return-value]
    total = 0
    with unscoped(db):
        rows = db.query(CourseUpload.location).filter(CourseUpload.institution_id == institution_id).all()
    for (loc,) in rows:
        if not loc:
            continue
        try:
            size = storage.get_size(loc)
        except Exception:
            size = None
        total += size or 0
    return total


def institution_counts(db: Session, institution_id: int) -> dict:
    with unscoped(db):
        by_role = dict(
            db.query(User.role, func.count(User.id))
            .filter(User.institution_id == institution_id)
            .group_by(User.role)
            .all()
        )
        courses = db.query(func.count(Course.id)).filter(Course.institution_id == institution_id).scalar() or 0
        last = db.query(func.max(AuditLog.created_at)).filter(AuditLog.institution_id == institution_id).scalar()
    roles = {UserRole.ADMIN: 0, UserRole.FACULTY: 0, UserRole.STUDENT: 0}
    for role, n in by_role.items():
        roles[UserRole(role) if not isinstance(role, UserRole) else role] = n
    return {
        "users": {
            "admins": roles[UserRole.ADMIN],
            "teachers": roles[UserRole.FACULTY],
            "students": roles[UserRole.STUDENT],
            "total": sum(roles.values()),
        },
        "courses": courses,
        "last_activity": last,
    }
