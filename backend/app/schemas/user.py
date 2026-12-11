from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.utils.constant.globals import UserRole


class UserBase(BaseModel):
    email: str


class UserCreate(UserBase):
    password: str
    first_name: str | None = None
    last_name: str | None = None
    role: UserRole | None = None


class UserLogin(UserBase):
    password: str


class User(UserBase):
    id: str | int
    first_name: Optional[str]
    last_name: Optional[str]
    is_active: bool
    role: UserRole | None
    created_at: datetime
    updated_at: datetime
    institution_id: Optional[int] = None
    must_change_password: bool = False
    last_login_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    is_active: bool | None = None
    role: UserRole | None = None


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    must_change_password: bool = False
    is_platform_admin: bool = False


class UsersResponse(BaseModel):
    items: list[User]
    total: int
    active_count: int
    inactive_count: int

class UserMe(UserBase):
    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: UserRole | None = None
    is_active: bool
    is_platform_admin: bool = False
    must_change_password: bool = False
    institution_id: Optional[int] = None
    institution: Optional[dict] = None
    impersonated_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None


class UserCreateAdmin(BaseModel):
    """Admin creates a member. Omit ``password`` to generate a one-time temporary password."""
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: UserRole = UserRole.STUDENT
    password: Optional[str] = None


class UserCreated(User):
    temporary_password: Optional[str] = None
