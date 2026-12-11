# fastapi
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm

# sqlalchemy
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import institution as institution_functions
from app.api.functions import user as user_functions
from app.core.dependencies import get_db
from app.core.tenancy import unscoped

# import
from app.core.throttle import enforce_ip_limit
from app.models.institution import Institution, UserInvite
from app.models.user import User as UserModel
from app.schemas.institution import (
    AcceptInvite,
    ChangePassword,
    InstitutionBrief,
    RegisterInstitution,
    RegisterInstitutionResult,
)
from app.schemas.user import Token
from app.utils.audit import log_audit
from app.utils.constant.globals import UserRole

router = APIRouter()

GENERIC_LOGIN_ERROR = "Incorrect username or password"


# ============> login/logout < ======================
# getting access token for login
@router.post("/login", response_model=Token)
async def login_for_access_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    institution: Optional[str] = Query(
        None, description="Optional institution slug from a branded login page"
    ),
    db: Session = Depends(get_db),
) -> Token:
    enforce_ip_limit(request, "login", 30)
    member = await auth_functions.authenticate_user(db, user=form_data)
    unauthorised = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=GENERIC_LOGIN_ERROR,
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not member:
        raise unauthorised
    if institution:
        # A slug hint narrows the login to that institution; a mismatch looks like a bad password
        # so the hint cannot be used to discover which institution an email belongs to.
        inst = auth_functions.get_institution(db, member.institution_id)
        if member.is_platform_admin or inst is None or inst.slug != institution.strip().lower():
            raise unauthorised

    auth_functions.check_account_usable(member, db)

    auth_functions.record_login(db, member)

    tokens = auth_functions.issue_tokens(member)

    log_audit(
        user_id=member.id,
        user_email=member.email,
        user_role=str(member.role),
        action="LOGIN",
        resource_type="USER",
        resource_id=member.id,
        resource_name=member.email,
        platform=bool(member.is_platform_admin),
    )
    return tokens


@router.post("/refresh", response_model=Token)
async def refresh_access_token(refresh_token: str, db: Session = Depends(get_db)):
    token = await auth_functions.refresh_access_token(db, refresh_token)
    return token


@router.get("/me")
async def get_current_user(
    current_user=Depends(auth_functions.get_current_user_any),
    db: Session = Depends(get_db),
):
    """Current user profile including their institution (null for platform admins)."""
    return user_functions.build_me(db, current_user)


@router.post("/change-password")
async def change_password(
    body: ChangePassword,
    current_user=Depends(auth_functions.get_current_user_any),
    db: Session = Depends(get_db),
):
    if not auth_functions.verify_password(body.current_password, current_user.password):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    institution_functions.validate_password(body.new_password, current=body.current_password)
    with unscoped(db):
        user = db.query(UserModel).filter(UserModel.id == current_user.id).first()
        user.password = auth_functions.hash_password(body.new_password)
        user.must_change_password = False
        user.password_changed_at = datetime.now(timezone.utc)
        db.commit()
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPDATE", resource_type="USER", resource_id=current_user.id,
        resource_name=current_user.email, details={"change": "password"},
        platform=bool(current_user.is_platform_admin),
    )
    return {"detail": "Password updated."}


@router.post("/accept-invite", response_model=Token)
async def accept_invite(body: AcceptInvite, request: Request, db: Session = Depends(get_db)):
    """Create the account an admin invited. The invite token is single-use and expires."""
    enforce_ip_limit(request, "invite", 20)
    institution_functions.validate_password(body.password)
    with unscoped(db):
        invite = (
            db.query(UserInvite)
            .filter(UserInvite.token_hash == institution_functions.hash_token(body.token))
            .first()
        )
        now = datetime.now(timezone.utc)
        if invite is None or invite.accepted_at or invite.revoked_at:
            raise HTTPException(status_code=400, detail="This invitation is invalid or has already been used.")
        expires = invite.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < now:
            raise HTTPException(status_code=400, detail="This invitation has expired. Ask your administrator for a new one.")
        inst = db.query(Institution).filter(Institution.id == invite.institution_id).first()
        if inst is None or not inst.is_active:
            raise HTTPException(status_code=403, detail=auth_functions.SUSPENDED_DETAIL)
        if db.query(UserModel.id).filter(UserModel.email == invite.email).first():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        institution_functions.ensure_user_capacity(db, inst)
        user = UserModel(
            institution_id=inst.id,
            email=invite.email,
            password=auth_functions.hash_password(body.password),
            first_name=body.first_name or invite.first_name,
            last_name=body.last_name or invite.last_name,
            role=UserRole(invite.role),
            is_active=True,
            password_changed_at=now,
        )
        db.add(user)
        invite.accepted_at = now
        db.commit()
        db.refresh(user)
    log_audit(
        user_id=user.id, user_email=user.email, user_role=str(user.role),
        action="CREATE", resource_type="USER", resource_id=user.id, resource_name=user.email,
        details={"via": "invite", "invite_id": invite.id},
    )
    auth_functions.record_login(db, user)
    return auth_functions.issue_tokens(user)


@router.post("/register-institution", response_model=RegisterInstitutionResult, status_code=201)
async def register_institution(body: RegisterInstitution, request: Request, db: Session = Depends(get_db)):
    """Self-serve signup: a school registers and becomes its own first admin (when enabled)."""
    enforce_ip_limit(request, "signup", 5, window_s=3600)
    with unscoped(db):
        if not institution_functions.signup_enabled(db):
            raise HTTPException(status_code=403, detail="Institution signup is not open on this platform.")
        institution_functions.validate_password(body.admin_password)
        inst = institution_functions.create_institution(
            db,
            name=body.institution_name,
            contact_email=body.contact_email or body.admin_email,
            timezone_name=body.timezone,
        )
        admin, _ = institution_functions.create_first_admin(
            db,
            inst,
            email=body.admin_email,
            first_name=body.admin_first_name,
            last_name=body.admin_last_name,
            password=body.admin_password,
        )
        db.commit()
        db.refresh(inst)
        db.refresh(admin)
    log_audit(
        user_id=admin.id, user_email=admin.email, user_role=str(admin.role),
        action="CREATE", resource_type="INSTITUTION", resource_id=inst.id, resource_name=inst.name,
        details={"via": "signup"}, institution_id=inst.id,
    )
    auth_functions.record_login(db, admin)
    tokens = auth_functions.issue_tokens(admin)
    return RegisterInstitutionResult(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        must_change_password=False,
        institution=InstitutionBrief(
            id=inst.id, name=inst.name, slug=inst.slug, logo_url=user_functions.logo_url(inst)
        ),
    )
