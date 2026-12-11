"""Platform console: manage institutions across the whole deployment.

Only platform administrators (users with ``is_platform_admin``) can call these routes; their
session is deliberately unscoped. Everything that changes state is written to the platform
audit log (audit rows with no institution)."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import institution as inst_fn
from app.api.functions import user as user_functions
from app.core.dependencies import get_db
from app.models.audit_log import AuditLog
from app.models.course import Course
from app.models.institution import AiUsage, Institution
from app.models.user import User
from app.schemas.institution import (
    AdminCredentials,
    DeleteInstitutionRequest,
    EnterInstitutionResponse,
    InstitutionCreate,
    InstitutionCreated,
    InstitutionList,
    InstitutionOut,
    InstitutionPatch,
    InstitutionWithStats,
    PlatformOverview,
    PlatformSettingsOut,
    PlatformSettingsPatch,
    SuspendRequest,
    UserCounts,
)
from app.schemas.pagination import PaginationParams
from app.core.addons import institution_addons, normalize_addons
from app.utils.audit import log_audit
from app.utils.constant.globals import UserRole

router = APIRouter()


def _out(inst: Institution) -> dict:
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


def _stats(db: Session, inst: Institution, with_storage: bool = False) -> dict:
    counts = inst_fn.institution_counts(db, inst.id)
    now = datetime.now(timezone.utc)
    return {
        "users": counts["users"],
        "courses": counts["courses"],
        "ai_calls_today": inst_fn.ai_calls_since(db, inst.id, inst_fn.utc_day_start()),
        "ai_calls_30d": inst_fn.ai_calls_since(db, inst.id, now - timedelta(days=30)),
        "storage_bytes": inst_fn.storage_bytes(db, inst.id) if with_storage else None,
        "last_activity": counts["last_activity"],
    }


def _get(db: Session, institution_id: int) -> Institution:
    inst = db.query(Institution).filter(Institution.id == institution_id).first()
    if inst is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    return inst


def _audit(actor, action: str, inst: Optional[Institution] = None, name: Optional[str] = None, details=None):
    log_audit(
        user_id=actor.id, user_email=actor.email, user_role="Platform admin",
        action=action, resource_type="INSTITUTION",
        resource_id=inst.id if inst else None,
        resource_name=name or (inst.name if inst else None),
        details={**(details or {}), **({"institution_id": inst.id} if inst else {})},
        platform=True,
    )


# ── institutions ─────────────────────────────────────────────────────────────

@router.get("/institutions", response_model=InstitutionList)
async def list_institutions(
    pagination: PaginationParams = Depends(),
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None, description="active | suspended"),
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    q = db.query(Institution)
    if search:
        like = f"%{search.strip().lower()}%"
        q = q.filter(func.lower(Institution.name).like(like) | func.lower(Institution.slug).like(like))
    if status == "active":
        q = q.filter(Institution.is_active.is_(True))
    elif status == "suspended":
        q = q.filter(Institution.is_active.is_(False))
    total = q.count()
    rows = (
        q.order_by(Institution.created_at.desc(), Institution.id.desc())
        .offset((pagination.page - 1) * pagination.size)
        .limit(pagination.size)
        .all()
    )
    items = [{**_out(i), "stats": _stats(db, i)} for i in rows]
    return {"items": items, "total": total, "page": pagination.page, "size": pagination.size}


@router.post("/institutions", response_model=InstitutionCreated, status_code=201)
async def create_institution(
    body: InstitutionCreate,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    try:
        addons = normalize_addons(body.addons)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    inst = inst_fn.create_institution(
        db,
        name=body.name,
        slug=body.slug,
        contact_email=body.contact_email or body.admin.email,
        timezone_name=body.timezone,
        plan=body.plan,
        max_users=body.max_users,
        ai_enabled=body.ai_enabled,
        ai_daily_quota=body.ai_daily_quota,
        addons=addons,
    )
    first, temp = inst_fn.create_first_admin(
        db,
        inst,
        email=body.admin.email,
        first_name=body.admin.first_name,
        last_name=body.admin.last_name,
        password=body.admin.password,
    )
    db.commit()
    db.refresh(inst)
    db.refresh(first)
    _audit(admin, "CREATE", inst, details={"admin_email": first.email, "addons": institution_addons(inst)})
    return {
        "institution": _out(inst),
        "admin": AdminCredentials(
            id=first.id,
            email=first.email,
            first_name=first.first_name,
            last_name=first.last_name,
            temp_password=temp,
        ),
    }


@router.get("/institutions/{institution_id}", response_model=InstitutionWithStats)
async def get_institution(
    institution_id: int,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    inst = _get(db, institution_id)
    return {**_out(inst), "stats": _stats(db, inst, with_storage=True)}


@router.patch("/institutions/{institution_id}", response_model=InstitutionOut)
async def update_institution(
    institution_id: int,
    body: InstitutionPatch,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    inst = _get(db, institution_id)
    data = body.model_dump(exclude_unset=True)
    addons_change = None
    if body.addons is not None:
        try:
            new_addons = normalize_addons(body.addons)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        before = institution_addons(inst)
        if new_addons != before:
            inst.addons = list(new_addons)  # always assign a new list so the change is tracked
            addons_change = {"before": before, "after": new_addons}
    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if len(name) < 2:
            raise HTTPException(status_code=422, detail="Institution name is required.")
        inst.name = name
    if data.get("slug"):
        new_slug = inst_fn.validate_slug(data["slug"])
        if new_slug != inst.slug:
            if db.query(Institution.id).filter(Institution.slug == new_slug, Institution.id != inst.id).first():
                raise HTTPException(status_code=409, detail="That slug is already taken.")
            inst.slug = new_slug
    if "contact_email" in data:
        ce = (data["contact_email"] or "").strip()
        inst.contact_email = inst_fn.validate_email(ce) if ce else None
    if data.get("timezone"):
        inst.timezone = data["timezone"].strip()[:64]
    if data.get("plan"):
        inst.plan = data["plan"].strip()[:30]
    if body.clear_max_users:
        inst.max_users = None
    elif data.get("max_users") is not None:
        inst.max_users = data["max_users"]
    if body.clear_ai_daily_quota:
        inst.ai_daily_quota = None
    elif data.get("ai_daily_quota") is not None:
        inst.ai_daily_quota = data["ai_daily_quota"]
    if data.get("ai_enabled") is not None:
        inst.ai_enabled = data["ai_enabled"]
    db.commit()
    db.refresh(inst)
    details = {k: v for k, v in data.items() if k != "addons"}
    if addons_change:
        details["addons"] = addons_change
    _audit(admin, "UPDATE", inst, details=details)
    return _out(inst)


@router.post("/institutions/{institution_id}/suspend", response_model=InstitutionOut)
async def suspend_institution(
    institution_id: int,
    body: SuspendRequest,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    inst = _get(db, institution_id)
    inst.is_active = False
    inst.suspended_reason = (body.reason or "").strip() or None
    db.commit()
    db.refresh(inst)
    _audit(admin, "SUSPEND", inst, details={"reason": inst.suspended_reason})
    return _out(inst)


@router.post("/institutions/{institution_id}/reactivate", response_model=InstitutionOut)
async def reactivate_institution(
    institution_id: int,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    inst = _get(db, institution_id)
    inst.is_active = True
    inst.suspended_reason = None
    db.commit()
    db.refresh(inst)
    _audit(admin, "REACTIVATE", inst)
    return _out(inst)


@router.delete("/institutions/{institution_id}")
async def delete_institution(
    institution_id: int,
    body: DeleteInstitutionRequest,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    """Permanently delete an institution and everything it owns. It must be suspended first and
    the request must repeat its slug."""
    inst = _get(db, institution_id)
    if inst.is_active:
        raise HTTPException(status_code=409, detail="Suspend the institution before deleting it.")
    if body.confirm_slug.strip().lower() != inst.slug:
        raise HTTPException(status_code=422, detail="confirm_slug does not match this institution's slug.")
    name, slug = inst.name, inst.slug
    counts = inst_fn.purge_institution(db, institution_id)
    log_audit(
        user_id=admin.id, user_email=admin.email, user_role="Platform admin",
        action="DELETE", resource_type="INSTITUTION", resource_id=institution_id, resource_name=name,
        details={"slug": slug, "deleted_rows": {k: v for k, v in counts.items() if v}}, platform=True,
    )
    return {"detail": f"Institution '{name}' deleted", "deleted_rows": {k: v for k, v in counts.items() if v}}


@router.post("/institutions/{institution_id}/enter", response_model=EnterInstitutionResponse)
async def enter_institution(
    institution_id: int,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    """Support access: a short-lived token that acts as the institution's first active Admin.
    Issuing it, and every write made with it, is audit-logged with the platform admin's identity."""
    inst = _get(db, institution_id)
    target = (
        db.query(User)
        .filter(User.institution_id == inst.id, User.role == UserRole.ADMIN, User.is_active.is_(True))
        .order_by(User.id)
        .first()
    )
    if target is None:
        raise HTTPException(status_code=409, detail="This institution has no active administrator to act as.")
    token = auth_functions.create_impersonation_token(admin, target)
    _audit(admin, "ENTER", inst, details={"acting_as_user_id": target.id, "acting_as_email": target.email,
                                          "expires_minutes": auth_functions.IMPERSONATION_MINUTES})
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": auth_functions.IMPERSONATION_MINUTES * 60,
        "institution": {"id": inst.id, "name": inst.name, "slug": inst.slug, "logo_url": user_functions.logo_url(inst)},
        "acting_as": {"user_id": target.id, "email": target.email, "role": "Admin"},
    }


# ── platform settings / overview / audit ─────────────────────────────────────

@router.get("/settings", response_model=PlatformSettingsOut)
async def get_platform_settings(
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    return {"signup_enabled": inst_fn.signup_enabled(db)}


@router.patch("/settings", response_model=PlatformSettingsOut)
async def update_platform_settings(
    body: PlatformSettingsPatch,
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    if body.signup_enabled is not None:
        inst_fn.set_setting(db, "signup_enabled", "true" if body.signup_enabled else "false")
        _audit(admin, "UPDATE", name="platform settings", details={"signup_enabled": body.signup_enabled})
    return {"signup_enabled": inst_fn.signup_enabled(db)}


@router.get("/overview", response_model=PlatformOverview)
async def platform_overview(
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    now = datetime.now(timezone.utc)
    by_role = dict(
        db.query(User.role, func.count(User.id))
        .filter(User.is_platform_admin.is_(False))
        .group_by(User.role)
        .all()
    )
    roles = {r: 0 for r in UserRole}
    for role, n in by_role.items():
        roles[UserRole(role) if not isinstance(role, UserRole) else role] = n
    total_inst = db.query(func.count(Institution.id)).scalar() or 0
    active = db.query(func.count(Institution.id)).filter(Institution.is_active.is_(True)).scalar() or 0
    return {
        "institutions_total": total_inst,
        "institutions_active": active,
        "institutions_suspended": total_inst - active,
        "users": UserCounts(
            admins=roles[UserRole.ADMIN], teachers=roles[UserRole.FACULTY],
            students=roles[UserRole.STUDENT], total=sum(roles.values()),
        ),
        "courses": db.query(func.count(Course.id)).scalar() or 0,
        "ai_calls_today": db.query(func.count(AiUsage.id)).filter(AiUsage.created_at >= inst_fn.utc_day_start()).scalar() or 0,
        "ai_calls_30d": db.query(func.count(AiUsage.id)).filter(AiUsage.created_at >= now - timedelta(days=30)).scalar() or 0,
        "new_institutions_30d": db.query(func.count(Institution.id)).filter(Institution.created_at >= now - timedelta(days=30)).scalar() or 0,
    }


@router.get("/audit-logs")
async def platform_audit_logs(
    pagination: PaginationParams = Depends(),
    action: Optional[str] = Query(None),
    institution_id: Optional[int] = Query(None, description="Only entries about this institution"),
    db: Session = Depends(get_db),
    admin=Depends(auth_functions.get_platform_admin),
):
    """Platform-level actions (institution create/suspend/delete/enter ...). Entries about a
    specific institution carry its id in ``details.institution_id``."""
    q = db.query(AuditLog).filter(AuditLog.institution_id.is_(None))
    if action:
        q = q.filter(AuditLog.action == action.upper())
    rows = q.order_by(AuditLog.id.desc()).all() if institution_id else None
    if institution_id:
        rows = [r for r in rows if (r.details or {}).get("institution_id") == institution_id]
        total = len(rows)
        start = (pagination.page - 1) * pagination.size
        page_rows = rows[start:start + pagination.size]
    else:
        total = q.count()
        page_rows = (
            q.order_by(AuditLog.id.desc())
            .offset((pagination.page - 1) * pagination.size)
            .limit(pagination.size)
            .all()
        )
    return {
        "items": [
            {
                "id": r.id,
                "created_at": r.created_at,
                "user_email": r.user_email,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "resource_name": r.resource_name,
                "details": r.details,
            }
            for r in page_rows
        ],
        "total": total,
        "page": pagination.page,
        "size": pagination.size,
    }
