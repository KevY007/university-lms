from typing import Annotated

# fastapi
from fastapi import APIRouter, Depends, HTTPException

# sqlalchemy
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import user as user_functions

# import
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from app.schemas.user import User, UserCreate, UserUpdate, UsersResponse

router = APIRouter()


# @user_module.get('/')
# async def read_auth_page():
#     return {"msg": "Auth page Initialization done"}


# get current user
@router.get("/me/", response_model=User)
async def read_current_user(
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
):
    return current_user


# create new user
@router.post("/", response_model=User, dependencies=[Depends(RoleChecker(["Admin"]))])
async def create_new_user(
    user: UserCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    db_user = await user_functions.get_user_by_email(db, user.email)
    if db_user:
        raise HTTPException(status_code=400, detail="User already exists")
    new_user = user_functions.create_new_user(db, user)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="USER", resource_id=new_user.id,
        resource_name=new_user.email,
        details={"role": str(user.role), "email": user.email},
    )
    return new_user


# get all user
@router.get(
    "/", response_model=UsersResponse, dependencies=[Depends(RoleChecker(["Admin"]))]
)
async def read_all_user(
    pagination: PaginationParams = Depends(), db: Session = Depends(get_db)
):
    """Get all users (active and inactive) with counts"""
    # Calculate skip: page 1 = skip 0, page 2 = skip size, etc.
    skip = (pagination.page - 1) * pagination.size
    return user_functions.read_all_user(db, skip, pagination.size)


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
    "/{user_id}/", response_model=User, dependencies=[Depends(RoleChecker(["Admin"]))]
)
async def update_user(
    user_id: int,
    user: UserUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    print(f"Received data: {user.model_dump()}")
    updated = await user_functions.update_user(db, user_id, user)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPDATE", resource_type="USER", resource_id=user_id,
        resource_name=getattr(updated, "email", None),
        details=user.model_dump(exclude_none=True),
    )
    return updated


# delete user
@router.delete(
    "/{user_id}/",
    dependencies=[Depends(RoleChecker(["Admin"]))],
)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[User, Depends(auth_functions.get_current_user)] = None,
):
    target = await user_functions.get_user_by_id(db, user_id)
    deleted_user = await user_functions.delete_user(db, user_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="USER", resource_id=user_id,
        resource_name=getattr(target, "email", None),
    )
    return deleted_user
