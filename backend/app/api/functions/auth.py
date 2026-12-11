from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.api.functions.user import get_user_by_email
from app.core.dependencies import get_db, oauth2_scheme
from app.core.tenancy import DENY, ALL, set_tenant, unscoped
from app.models.institution import Institution
from app.models.user import User as UserModel
from app.schemas.user import Token
from app.utils.env import (
    ACCESS_TOKEN_EXPIRE_DAYS,
    ALGORITHM,
    REFRESH_SECRET_KEY,
    SECRET_KEY,
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

IMPERSONATION_MINUTES = 60
SUSPENDED_DETAIL = "This institution's access has been suspended. Contact the institution administrator."
INACTIVE_DETAIL = "This account has been deactivated. Contact your institution administrator."


# =====================> login/logout <============================
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def get_institution(db: Session, institution_id: Optional[int]) -> Optional[Institution]:
    if institution_id is None:
        return None
    with unscoped(db):
        return db.query(Institution).filter(Institution.id == institution_id).first()


async def authenticate_user(db: Session, user: OAuth2PasswordRequestForm):
    """Return the user when the password matches, else False. Lookup is global (emails are
    unique across the platform); callers apply active/suspended checks afterwards."""
    member = await get_user_by_email(db, user.username)
    if not member:
        # burn comparable time so unknown emails are not distinguishable by latency
        pwd_context.dummy_verify()
        return False
    if not verify_password(user.password, member.password):
        return False
    return member


def token_claims(member: UserModel) -> dict:
    return {
        "id": member.id,
        "email": member.email,
        "role": member.role,
        "institution_id": member.institution_id,
    }


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def create_refresh_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(days=7)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, REFRESH_SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def check_account_usable(member: UserModel, db: Session) -> None:
    """Raise 403 for deactivated users and suspended institutions."""
    if not member.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=INACTIVE_DETAIL)
    if not member.is_platform_admin:
        institution = get_institution(db, member.institution_id)
        if institution is None or not institution.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SUSPENDED_DETAIL)


def record_login(db: Session, member: UserModel) -> None:
    """Stamp ``last_login_at``. Every way of starting or continuing a signed-in session (password
    login, token refresh, accepting an invite, institution signup) goes through here."""
    with unscoped(db):
        member.last_login_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(member)


async def refresh_access_token(db: Session, refresh_token: str):
    try:
        payload = jwt.decode(refresh_token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | int | None = payload.get("id")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        with unscoped(db):
            member = db.query(UserModel).filter(UserModel.id == int(user_id)).first()
        if member is None:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        claimed = payload.get("institution_id")
        if "institution_id" in payload and claimed != member.institution_id:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        check_account_usable(member, db)
        record_login(db, member)
        access_token_expires = timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
        access_token = create_access_token(
            data=token_claims(member),
            expires_delta=access_token_expires,
        )
        return Token(
            access_token=access_token, refresh_token=refresh_token, token_type="bearer"
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")


def issue_tokens(member: UserModel, extra_claims: dict | None = None) -> Token:
    """Access + refresh token pair for ``member`` (synchronous convenience for routers)."""
    from app.utils.env import REFRESH_TOKEN_EXPIRE_DAYS

    claims = {**token_claims(member), **(extra_claims or {})}
    access = create_access_token(claims, timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS))
    to_encode = {**token_claims(member), "exp": datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)}
    refresh = jwt.encode(to_encode, REFRESH_SECRET_KEY, algorithm=ALGORITHM)
    return Token(
        access_token=access,
        refresh_token=refresh,
        token_type="bearer",
        must_change_password=bool(member.must_change_password),
        is_platform_admin=bool(member.is_platform_admin),
    )


def create_impersonation_token(platform_admin: UserModel, target_admin: UserModel) -> str:
    """Short-lived token that acts as ``target_admin`` while remembering who really signed in."""
    claims = {
        **token_claims(target_admin),
        "impersonator_id": platform_admin.id,
    }
    return create_access_token(claims, timedelta(minutes=IMPERSONATION_MINUTES))


# ── request authentication ────────────────────────────────────────────────────

def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise _credentials_exception()


def _load_user(db: Session, payload: dict) -> Optional[UserModel]:
    with unscoped(db):
        uid = payload.get("id")
        if uid is not None:
            try:
                return db.query(UserModel).filter(UserModel.id == int(uid)).first()
            except (TypeError, ValueError):
                return None
        email = payload.get("email")
        if email:
            return db.query(UserModel).filter(UserModel.email == email).first()
    return None


async def authenticate_token(
    token: str,
    db: Session,
    *,
    mode: str = "tenant",
) -> UserModel:
    """Validate ``token`` and scope ``db`` to the caller's institution.

    mode:
      "tenant"   - ordinary institution routes. Platform admins are refused (they must
                   enter an institution, which issues an impersonation token).
      "any"      - /users/me, change-password, ...: platform admins allowed, no tenant data.
      "platform" - /platform routes: platform admins only; session unscoped.
    """
    payload = decode_access_token(token)
    user = _load_user(db, payload)
    if user is None:
        raise _credentials_exception()
    # the token must describe the user as the database knows them
    if "institution_id" in payload and payload.get("institution_id") != user.institution_id:
        raise _credentials_exception()

    impersonator_id = payload.get("impersonator_id")
    if impersonator_id is not None:
        with unscoped(db):
            impersonator = db.query(UserModel).filter(UserModel.id == int(impersonator_id)).first()
        if (
            impersonator is None
            or not impersonator.is_active
            or not impersonator.is_platform_admin
            or user.is_platform_admin
            or user.institution_id is None
        ):
            raise _credentials_exception()
        if mode == "platform":
            raise HTTPException(status_code=403, detail="Not available while acting inside an institution")
        if not user.is_active:
            raise HTTPException(status_code=403, detail=INACTIVE_DETAIL)
        # Platform admins may enter suspended institutions (support, data export).
        set_tenant(db, user.institution_id)
        return user

    if not user.is_active:
        raise HTTPException(status_code=403, detail=INACTIVE_DETAIL)

    if user.is_platform_admin:
        if mode == "platform":
            set_tenant(db, ALL)
            return user
        if mode == "any":
            set_tenant(db, DENY)
            return user
        raise HTTPException(
            status_code=403,
            detail="Platform administrators must enter an institution to use this API.",
        )

    if mode == "platform":
        raise HTTPException(status_code=403, detail="Platform administrator access required")

    check_account_usable(user, db)
    set_tenant(db, user.institution_id)
    return user


async def verify_token(token: str, db: Session):
    """Verify a raw JWT string and return the user (also scopes ``db``).

    Used directly by endpoints that accept the token as a query parameter
    (media streaming, WebSocket)."""
    return await authenticate_token(token, db, mode="tenant")


# get current users info
async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
):
    return await authenticate_token(token, db, mode="tenant")


async def get_current_user_any(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
):
    """Any authenticated account, including platform admins (who see no tenant data)."""
    return await authenticate_token(token, db, mode="any")


async def get_platform_admin(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
):
    """Platform administrators only; the session is unscoped for the platform console."""
    return await authenticate_token(token, db, mode="platform")
