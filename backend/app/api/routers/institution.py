"""Institution admin console: profile, branding, settings, usage and exports.

Everything here is scoped to the caller's own institution by the auth dependency; an Admin of
one institution can never read or change another's."""
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.api.functions import institution as inst_fn
from app.api.functions import members as members_fn
from app.api.functions import user as user_functions
from app.core.addons import institution_addons
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.core.storage import get_storage, tenant_key
from app.core.tenancy import unscoped
from app.models.institution import Institution
from app.models.user import User
from app.schemas.institution import (
    InstitutionProfile,
    InstitutionProfilePatch,
    InstitutionSettingsOut,
    InstitutionSettingsPatch,
    InstitutionUsage,
)
from app.utils.audit import log_audit

ADDONS_READONLY = "Add-ons are managed by the platform administrator."

router = APIRouter()
_admin_only = [Depends(RoleChecker(["Admin"]))]

LOGO_MAX_BYTES = 1_000_000
LOGO_TYPES = {  # magic bytes -> extension (SVG is refused: it can carry scripts)
    b"\x89PNG\r\n\x1a\n": ".png",
    b"\xff\xd8\xff": ".jpg",
    b"RIFF": ".webp",
}


def _institution(db: Session, user) -> Institution:
    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == user.institution_id).first()
    if inst is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    return inst


def _profile(inst: Institution) -> dict:
    return {
        "id": inst.id,
        "name": inst.name,
        "slug": inst.slug,
        "logo_url": user_functions.logo_url(inst),
        "timezone": inst.timezone,
        "contact_email": inst.contact_email,
        "plan": inst.plan,
        "is_active": inst.is_active,
        "suspended_reason": inst.suspended_reason,
        "max_users": inst.max_users,
        "ai_enabled": inst.ai_enabled,
        "ai_daily_quota": inst.ai_daily_quota,
        "addons": institution_addons(inst),
        "created_at": inst.created_at,
    }


def _ai_settings(db: Session, inst: Institution) -> dict:
    used = inst_fn.ai_calls_since(db, inst.id, inst_fn.utc_day_start())
    remaining = None if inst.ai_daily_quota is None else max(inst.ai_daily_quota - used, 0)
    return {
        "allowed_by_platform": inst.ai_enabled,
        "enabled": inst.ai_enabled and inst.ai_admin_enabled,
        "daily_quota": inst.ai_daily_quota,
        "used_today": used,
        "remaining_today": remaining,
    }


def _semester(db: Session) -> dict:
    cfg = course_functions.get_or_create_semester_config(db)
    return {
        "current_semester": cfg.current_semester,
        "current_year": cfg.current_year,
        "is_self_registration_open": cfg.is_self_registration_open,
    }


def _audit(user, action: str, name: str, details=None):
    log_audit(
        user_id=user.id, user_email=user.email, user_role=str(user.role),
        action=action, resource_type="INSTITUTION", resource_id=user.institution_id,
        resource_name=name, details=details,
    )


# ── profile ──────────────────────────────────────────────────────────────────

@router.get("", response_model=InstitutionProfile)
async def get_profile(
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    """Any member can read their institution's public profile (name, logo, timezone)."""
    return _profile(_institution(db, current_user))


@router.patch("", response_model=InstitutionProfile, dependencies=_admin_only)
async def update_profile(
    body: InstitutionProfilePatch,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    if body.addons is not None:
        raise HTTPException(status_code=403, detail=ADDONS_READONLY)
    inst = _institution(db, current_user)
    data = body.model_dump(exclude_unset=True)
    with unscoped(db):
        if "name" in data:
            name = (data["name"] or "").strip()
            if len(name) < 2 or len(name) > 150:
                raise HTTPException(status_code=422, detail="Institution name must be 2-150 characters.")
            inst.name = name
        if "timezone" in data and data["timezone"]:
            inst.timezone = data["timezone"].strip()[:64]
        if "contact_email" in data:
            ce = (data["contact_email"] or "").strip()
            inst.contact_email = inst_fn.validate_email(ce) if ce else None
        db.commit()
        db.refresh(inst)
    _audit(current_user, "UPDATE", inst.name, details=data)
    return _profile(inst)


def _sniff_logo(data: bytes) -> str:
    for magic, ext in LOGO_TYPES.items():
        if data.startswith(magic):
            if ext == ".webp" and data[8:12] != b"WEBP":
                continue
            return ext
    raise HTTPException(status_code=415, detail="Logo must be a PNG, JPEG or WebP image.")


@router.post("/logo", response_model=InstitutionProfile, dependencies=_admin_only)
async def upload_logo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    data = await file.read(LOGO_MAX_BYTES + 1)
    if len(data) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Logo is too large (limit 1 MB).")
    ext = _sniff_logo(data)
    inst = _institution(db, current_user)
    key = tenant_key(inst.id, f"branding/logo{ext}")
    storage = get_storage()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"logo{ext}"
        path.write_bytes(data)
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}[ext]
        storage.save_path(path, key, content_type=mime)
    with unscoped(db):
        old = inst.logo_key
        inst.logo_key = key
        db.commit()
        db.refresh(inst)
    if old and old != key:
        try:
            storage.delete(old)
        except Exception:
            pass
    _audit(current_user, "UPDATE", inst.name, details={"logo": "uploaded"})
    return _profile(inst)


@router.delete("/logo", response_model=InstitutionProfile, dependencies=_admin_only)
async def delete_logo(
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    inst = _institution(db, current_user)
    old = inst.logo_key
    with unscoped(db):
        inst.logo_key = None
        db.commit()
        db.refresh(inst)
    if old:
        try:
            get_storage().delete(old)
        except Exception:
            pass
    _audit(current_user, "UPDATE", inst.name, details={"logo": "removed"})
    return _profile(inst)


# ── settings ─────────────────────────────────────────────────────────────────

def _settings_payload(db: Session, inst: Institution) -> dict:
    return {
        "profile": _profile(inst),
        "ai": _ai_settings(db, inst),
        "semester": _semester(db),
        "limits": {"max_users": inst.max_users, "plan": inst.plan},
    }


@router.get("/settings", response_model=InstitutionSettingsOut, dependencies=_admin_only)
async def get_settings(
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    return _settings_payload(db, _institution(db, current_user))


@router.patch("/settings", response_model=InstitutionSettingsOut, dependencies=_admin_only)
async def update_settings(
    body: InstitutionSettingsPatch,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    if body.addons is not None:
        raise HTTPException(status_code=403, detail=ADDONS_READONLY)
    inst = _institution(db, current_user)
    changes = {}
    if body.ai_enabled is not None:
        with unscoped(db):
            inst.ai_admin_enabled = body.ai_enabled
            db.commit()
        changes["ai_enabled"] = body.ai_enabled
    if body.semester is not None:
        cfg = course_functions.get_or_create_semester_config(db)
        patch = body.semester
        if patch.current_semester is not None:
            if patch.current_semester not in cfg.SEMESTER_SEQUENCE:
                raise HTTPException(status_code=422, detail="Semester must be Spring, Summer or Fall.")
            cfg.current_semester = patch.current_semester
        if patch.current_year is not None:
            if not 2000 <= patch.current_year <= 2100:
                raise HTTPException(status_code=422, detail="Enter a valid year.")
            cfg.current_year = patch.current_year
        if patch.is_self_registration_open is not None:
            cfg.is_self_registration_open = patch.is_self_registration_open
        db.commit()
        changes["semester"] = body.semester.model_dump(exclude_none=True)
    if changes:
        _audit(current_user, "UPDATE", inst.name, details={"settings": changes})
    db.refresh(inst)
    return _settings_payload(db, inst)


@router.post("/settings/semester/advance", dependencies=_admin_only)
async def advance_semester(
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    """Move to the next semester and deactivate the current semester's courses."""
    result = course_functions.advance_semester(db)
    _audit(current_user, "UPDATE", _institution(db, current_user).name, details={"advance_semester": result})
    return result


# ── usage ────────────────────────────────────────────────────────────────────

@router.get("/usage", response_model=InstitutionUsage, dependencies=_admin_only)
async def get_usage(
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    inst = _institution(db, current_user)
    counts = inst_fn.institution_counts(db, inst.id)
    inactive = db.query(func.count(User.id)).filter(User.is_active.is_(False)).scalar() or 0
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return {
        "users": counts["users"],
        "inactive_users": inactive,
        "courses": counts["courses"],
        "storage_bytes": inst_fn.storage_bytes(db, inst.id),
        "max_users": inst.max_users,
        "ai": _ai_settings(db, inst),
        "ai_calls_this_month": inst_fn.ai_calls_since(db, inst.id, month_start),
    }


# ── exports ──────────────────────────────────────────────────────────────────

_EXPORTS: dict[str, Callable[[Session], Iterator[str]]] = {
    "users": members_fn.export_users,
    "enrolments": members_fn.export_enrolments,
    "grades": members_fn.export_grades,
    "audit-log": members_fn.export_audit,
}


@router.get("/exports/{name}.csv", dependencies=_admin_only)
async def export_csv(
    name: str,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    """CSV download of users, enrolments, grades or the audit log (own institution only)."""
    builder = _EXPORTS.get(name)
    if builder is None:
        raise HTTPException(status_code=404, detail="Unknown export. Use users, enrolments, grades or audit-log.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    _audit(current_user, "EXPORT", f"{name}.csv")
    return StreamingResponse(
        builder(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}-{stamp}.csv"'},
    )
