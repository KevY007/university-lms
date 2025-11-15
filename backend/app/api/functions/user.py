from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.models.user import User as UserModel
from app.schemas.user import UserCreate, UserUpdate

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def get_user_by_email(db: Session, email: str):
    return db.query(UserModel).filter(UserModel.email == email).first()


async def get_user_by_id(db: Session, user_id: int):
    db_user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


def create_new_user(db: Session, user: UserCreate):
    from app.utils.constant.globals import UserRole
    
    hashed_password = pwd_context.hash(user.password)
    user_role = user.role if user.role is not None else UserRole.STUDENT
    
    new_user = UserModel(
        email=user.email,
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
