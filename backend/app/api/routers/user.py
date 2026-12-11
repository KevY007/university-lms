from typing import Annotated, Optional

# fastapi
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

# sqlalchemy
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import institution as inst_fn
from app.api.functions import members as members_fn
from app.api.functions import user as user_functions

# import
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.core.tenancy import unscoped
from app.models.institution import UserInvite
from app.schemas.institution import (
    ImportResult,
    InviteCreate,
    InviteCreated,
    InviteOut,
    ProfileUpdate,
    ResetPasswordResult,
)
from app.schemas.pagination import PaginationParams
from app.schemas.user import (
    User,
    UserCreateAdmin,
    UserCreated,
    UserMe,
    UserUpdate,
    UsersResponse,
)
from app.utils.audit import log_audit

router = APIRouter()

_admin_only = [Depends(RoleChecker(["Admin"]))]


def _audit(actor, action: str, target=None, details=None, resource_name=None, resource_id=None):
    log_audit(
        user_id=actor.id, user_email=actor.email, user_role=str(actor.role),
        action=action, resource_type="USER",
        resource_id=resource_id if resource_id is not None else getattr(target, "id", None),
        resource_name=resource_name or getattr(target, "email", None),
        details=details,
    )


# ── current user ─────────────────────────────────────────────────────────────

@router.get("/me/", response_model=UserMe)
async def read_current_user(
    current_user=Depends(auth_functions.get_current_user_any),
    db: Session = Depends(get_db),
):
    return user_functions.build_me(db, current_user)


@router.patch("/me/", response_model=UserMe)
async def update_current_user(
    body: ProfileUpdate,
    current_user=Depends(auth_functions.get_current_user_any),
    db: Session = Depends(get_db),
):
    """Edit your own name. Role, status and institution can only be changed by an admin."""
    data = body.model_dump(exclude_unset=True)
    with unscoped(db):
        me = db.query(user_functions.UserModel).filter(user_functions.UserModel.id == current_user.id).first()
        for key in ("first_name", "last_name"):
            if key in data:
                value = (data[key] or "").strip()
                if len(value) > 50:
                    raise HTTPException(status_code=422, detail=f"{key} is too long (max 50 characters).")
                setattr(me, key, value or None)
        db.commit()
        db.refresh(me)
    _audit(current_user, "UPDATE", me, details={"fields": sorted(data)})
    return user_functions.build_me(db, me)


# ── invites (declared before /{user_id}/ routes) ─────────────────────────────

@router.post("/invites/", response_model=InviteCreated, status_code=201, dependencies=_admin_only)
async def create_invite(
    body: InviteCreate,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    email = inst_fn.validate_email(body.email)
    inst = members_fn._institution(db, current_user)
    inst_fn.ensure_user_capacity(db, inst)
    with unscoped(db):
        if db.query(user_functions.UserModel.id).filter(
            user_functions.func.lower(user_functions.UserModel.email) == email
        ).first():
            raise HTTPException(status_code=409, detail="A user with this email already exists.")
    invite, token = inst_fn.new_invite(
        db,
        institution_id=current_user.institution_id,
        email=email,
        role=body.role.value,
        first_name=body.first_name,
        last_name=body.last_name,
        created_by=current_user.id,
    )
    db.commit()
    db.refresh(invite)
    _audit(current_user, "CREATE", resource_name=email, resource_id=invite.id,
           details={"invite": True, "role": body.role.value})
    return {
        "invite": members_fn.invite_out(invite),
        "token": token,
        "accept_path": f"/accept-invite?token={token}",
    }


@router.get("/invites/", response_model=list[InviteOut], dependencies=_admin_only)
async def list_invites(
    status: Optional[str] = Query(None, description="pending | accepted | revoked | expired"),
    db: Session = Depends(get_db),
):
    invites = db.query(UserInvite).order_by(UserInvite.id.desc()).limit(500).all()
    out = [members_fn.invite_out(i) for i in invites]
    if status:
        out = [i for i in out if i["status"] == status]
    return out


@router.delete("/invites/{invite_id}/", dependencies=_admin_only)
async def revoke_invite(
    invite_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    from datetime import datetime, timezone

    invite = db.query(UserInvite).filter(UserInvite.id == invite_id).first()
    if invite is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if invite.accepted_at:
        raise HTTPException(status_code=409, detail="This invitation has already been accepted.")
    invite.revoked_at = datetime.now(timezone.utc)
    db.commit()
    _audit(current_user, "DELETE", resource_name=invite.email, resource_id=invite.id, details={"invite": True})
    return {"detail": "Invitation revoked"}


# ── bulk import ──────────────────────────────────────────────────────────────

@router.post("/import/", response_model=ImportResult, dependencies=_admin_only)
async def import_users(
    file: UploadFile = File(..., description="CSV with columns: email, first_name, last_name, role, courses"),
    dry_run: bool = Form(False),
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    raw = await file.read(members_fn.MAX_IMPORT_BYTES + 1)
    result = members_fn.import_members(db, current_user, raw, dry_run)
    if not dry_run:
        _audit(current_user, "CREATE", resource_name="bulk import",
               details={"created": result["created"], "skipped": result["skipped"], "errors": result["errors"]})
    return result


# ── members ──────────────────────────────────────────────────────────────────

# create new user
@router.post("/", response_model=UserCreated, status_code=200, dependencies=_admin_only)
async def create_new_user(
    user: UserCreateAdmin,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    new_user, temp = members_fn.create_member(
        db,
        current_user,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role,
        password=user.password,
    )
    _audit(current_user, "CREATE", new_user,
           details={"role": str(user.role), "email": new_user.email, "temporary_password": temp is not None})
    out = UserCreated.model_validate(new_user)
    out.temporary_password = temp
    return out


# get all user
@router.get("/", response_model=UsersResponse, dependencies=_admin_only)
async def read_all_user(
    pagination: PaginationParams = Depends(),
    search: Optional[str] = Query(None, description="Matches name or email"),
    role: Optional[str] = Query(None, description="Student | Faculty | Admin"),
    status: Optional[str] = Query(None, description="active | inactive | all"),
    sort: str = Query("created", description="name | email | role | created | last_login"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    """Members of the caller's institution with counts (supports search, filters and sorting)."""
    skip = (pagination.page - 1) * pagination.size
    result = members_fn.list_members(
        db, search=search, role=role, status=status, sort=sort, order=order, skip=skip, limit=pagination.size
    )
    return result


# get user by id
@router.get(
    "/{user_id}/",
    response_model=User,
)
async def read_user_by_id(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    # Only Admin, Faculty, or the User themselves can view a profile
    if current_user.role not in ["Admin", "Faculty"] and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Insufficient permissions to view this user")

    return await user_functions.get_user_by_id(db, user_id)


# update user
@router.patch(
    "/{user_id}/", response_model=User, dependencies=_admin_only
)
async def update_user(
    user_id: int,
    user: UserUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    target = members_fn.get_member(db, user_id)
    updated = members_fn.update_member(
        db,
        current_user,
        target,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role,
        is_active=user.is_active,
        fields_set=user.model_fields_set,
    )
    _audit(current_user, "UPDATE", updated, details=user.model_dump(exclude_none=True))
    return updated


@router.post("/{user_id}/deactivate/", response_model=User, dependencies=_admin_only)
async def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    target = members_fn.get_member(db, user_id)
    updated = members_fn.update_member(db, current_user, target, is_active=False)
    _audit(current_user, "UPDATE", updated, details={"is_active": False})
    return updated


@router.post("/{user_id}/reactivate/", response_model=User, dependencies=_admin_only)
async def reactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    target = members_fn.get_member(db, user_id)
    inst = members_fn._institution(db, current_user)
    updated = members_fn.update_member(db, current_user, target, is_active=True)
    _audit(current_user, "UPDATE", updated, details={"is_active": True})
    return updated


@router.post("/{user_id}/reset-password/", response_model=ResetPasswordResult, dependencies=_admin_only)
async def reset_user_password(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(auth_functions.get_current_user),
):
    """Set a one-time temporary password (shown once); the user must change it at next login."""
    target = members_fn.get_member(db, user_id)
    temp = members_fn.reset_password(db, target)
    _audit(current_user, "UPDATE", target, details={"reset_password": True})
    return {"temporary_password": temp, "must_change_password": True}


# delete user
@router.delete(
    "/{user_id}/",
    dependencies=_admin_only,
)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    target = members_fn.get_member(db, user_id)
    email = target.email
    members_fn.delete_member(db, current_user, target)
    _audit(current_user, "DELETE", resource_name=email, resource_id=user_id)
    return {"msg": f"{email} deleted successfully"}
