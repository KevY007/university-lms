from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.addons import institution_addons
from app.models.user import User as UserModel
from app.schemas.user import UserCreate, UserUpdate

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def get_user_by_email(db: Session, email: str):
    """Global lookup: emails are unique across the whole platform (one account = one
    institution), so this deliberately ignores tenant scoping."""
    from app.core.tenancy import unscoped

    with unscoped(db):
        return db.query(UserModel).filter(func.lower(UserModel.email) == (email or "").strip().lower()).first()


async def get_user_by_id(db: Session, user_id: int):
    db_user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


def logo_url(institution) -> str | None:
    """Public URL of an institution's logo (served unauthenticated for the branded login)."""
    if institution is None or not institution.logo_key:
        return None
    stamp = int(institution.updated_at.timestamp()) if institution.updated_at else 0
    return f"/public/institutions/{institution.slug}/logo?v={stamp}"


def build_me(db: Session, user: UserModel) -> dict:
    """Current-user payload: profile + institution branding + flags the UI needs."""
    from app.core.tenancy import IMPERSONATOR_ID, unscoped
    from app.models.institution import Institution

    institution = None
    if user.institution_id is not None:
        with unscoped(db):
            institution = db.query(Institution).filter(Institution.id == user.institution_id).first()
    return {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.role,
        "is_active": user.is_active,
        "is_platform_admin": bool(user.is_platform_admin),
        "must_change_password": bool(user.must_change_password),
        "institution_id": user.institution_id,
        "institution": (
            {"id": institution.id, "name": institution.name, "slug": institution.slug, "logo_url": logo_url(institution), "addons": institution_addons(institution)}
            if institution
            else None
        ),
        "impersonated_by": IMPERSONATOR_ID.get(),
        "created_at": user.created_at,
        "updated_at": user.updated_at,
        "last_login_at": user.last_login_at,
    }


def create_new_user(db: Session, user: UserCreate):
    from app.utils.constant.globals import UserRole
    
    hashed_password = pwd_context.hash(user.password)
    user_role = user.role if user.role is not None else UserRole.STUDENT
    
    new_user = UserModel(
        email=(user.email or "").strip().lower(),
        password=hashed_password,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user_role,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


def read_all_user(db: Session, skip: int, limit: int):
    """Get all users with pagination and counts"""
    # Get total count
    total = db.query(UserModel).count()
    
    # Get active and inactive counts
    active_count = db.query(UserModel).filter(UserModel.is_active == True).count()
    inactive_count = db.query(UserModel).filter(UserModel.is_active == False).count()
    
    # Get paginated users
    users = db.query(UserModel).offset(skip).limit(limit).all()
    
    return {
        "items": users,
        "total": total,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }


async def update_user(db: Session, user_id: int, user: UserUpdate):
    db_user = await get_user_by_id(db, user_id)
    updated_data = user.model_dump(exclude_unset=True)  # partial update
    for key, value in updated_data.items():
        setattr(db_user, key, value)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


async def delete_user(db: Session, user_id: int):
    db_user = await get_user_by_id(db, user_id)
    db.delete(db_user)
    db.commit()
    # db.refresh(db_user)
    return {"msg": f"{db_user.email} deleted successfully"}
