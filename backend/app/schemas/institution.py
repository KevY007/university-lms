"""Schemas for institutions, platform console, invites, imports and institution settings."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.utils.constant.globals import UserRole


class InstitutionPublic(BaseModel):
    """The only fields exposed without authentication (branded login page)."""
    name: str
    slug: str
    logo_url: Optional[str] = None


class InstitutionBrief(BaseModel):
    id: int
    name: str
    slug: str
    logo_url: Optional[str] = None
    addons: List[str] = Field(default_factory=list)


class InstitutionOut(BaseModel):
    id: int
    name: str
    slug: str
    logo_url: Optional[str] = None
    timezone: str
    contact_email: Optional[str] = None
    plan: str
    is_active: bool
    suspended_reason: Optional[str] = None
    max_users: Optional[int] = None
    ai_enabled: bool
    ai_daily_quota: Optional[int] = None
    addons: List[str] = Field(default_factory=list, description="Enabled add-on keys; read-only for institutions")
    created_at: Optional[datetime] = None


class UserCounts(BaseModel):
    admins: int = 0
    teachers: int = 0
    students: int = 0
    total: int = 0


class InstitutionStats(BaseModel):
    users: UserCounts
    courses: int
    ai_calls_today: int
    ai_calls_30d: int
    storage_bytes: Optional[int] = None
    last_activity: Optional[datetime] = None


class InstitutionWithStats(InstitutionOut):
    stats: InstitutionStats


class InstitutionList(BaseModel):
    items: List[InstitutionWithStats]
    total: int
    page: int
    size: int


class FirstAdmin(BaseModel):
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    password: Optional[str] = Field(None, description="Omit to generate a one-time temporary password")


class InstitutionCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    contact_email: Optional[str] = None
    timezone: str = "UTC"
    plan: str = "free"
    max_users: Optional[int] = Field(None, ge=1)
    ai_enabled: bool = True
    ai_daily_quota: Optional[int] = Field(None, ge=0)
    addons: List[str] = Field(default_factory=list)
    admin: FirstAdmin


class InstitutionPatch(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    contact_email: Optional[str] = None
    timezone: Optional[str] = None
    plan: Optional[str] = None
    max_users: Optional[int] = Field(None, ge=1)
    clear_max_users: bool = False
    ai_enabled: Optional[bool] = None
    ai_daily_quota: Optional[int] = Field(None, ge=0)
    clear_ai_daily_quota: bool = False
    addons: Optional[List[str]] = Field(None, description="Replaces the institution's enabled add-ons")


class AdminCredentials(BaseModel):
    id: int
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    temp_password: Optional[str] = Field(None, description="Shown once; the admin must change it at first login")


class InstitutionCreated(BaseModel):
    institution: InstitutionOut
    admin: AdminCredentials


class SuspendRequest(BaseModel):
    reason: Optional[str] = None


class DeleteInstitutionRequest(BaseModel):
    confirm_slug: str


class EnterInstitutionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    institution: InstitutionBrief
    acting_as: dict


class PlatformSettingsOut(BaseModel):
    signup_enabled: bool


class PlatformSettingsPatch(BaseModel):
    signup_enabled: Optional[bool] = None


class PlatformOverview(BaseModel):
    institutions_total: int
    institutions_active: int
    institutions_suspended: int
    users: UserCounts
    courses: int
    ai_calls_today: int
    ai_calls_30d: int
    new_institutions_30d: int


class PublicConfig(BaseModel):
    signup_enabled: bool


# ── institution admin ────────────────────────────────────────────────────────

class InstitutionProfile(InstitutionOut):
    pass


class InstitutionProfilePatch(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    contact_email: Optional[str] = None
    # Not changeable here: the router answers 403 if a client sends it.
    addons: Optional[List[str]] = Field(None, exclude=True)


class AiSettingsOut(BaseModel):
    allowed_by_platform: bool
    enabled: bool
    daily_quota: Optional[int] = None
    used_today: int
    remaining_today: Optional[int] = None


class SemesterSettingsOut(BaseModel):
    current_semester: str
    current_year: int
    is_self_registration_open: bool


class InstitutionSettingsOut(BaseModel):
    profile: InstitutionProfile
    ai: AiSettingsOut
    semester: SemesterSettingsOut
    limits: dict


class SemesterSettingsPatch(BaseModel):
    current_semester: Optional[str] = None
    current_year: Optional[int] = None
    is_self_registration_open: Optional[bool] = None


class InstitutionSettingsPatch(BaseModel):
    ai_enabled: Optional[bool] = None
    addons: Optional[List[str]] = Field(None, exclude=True)  # rejected by the router: platform-managed
    semester: Optional[SemesterSettingsPatch] = None


class InstitutionUsage(BaseModel):
    users: UserCounts
    inactive_users: int
    courses: int
    storage_bytes: Optional[int] = None
    max_users: Optional[int] = None
    ai: AiSettingsOut
    ai_calls_this_month: int


# ── invites / members ────────────────────────────────────────────────────────

class InviteCreate(BaseModel):
    email: str
    role: UserRole = UserRole.STUDENT
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class InviteOut(BaseModel):
    id: int
    email: str
    role: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    status: str  # pending | accepted | revoked | expired


class InviteCreated(BaseModel):
    invite: InviteOut
    token: str = Field(description="Shown once; give the invitee the link built from it")
    accept_path: str


class AcceptInvite(BaseModel):
    token: str
    password: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class ResetPasswordResult(BaseModel):
    temporary_password: str
    must_change_password: bool = True


class ChangePassword(BaseModel):
    current_password: str
    new_password: str


class ProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class ImportRow(BaseModel):
    row: int
    email: Optional[str] = None
    status: str  # created | skipped | error
    errors: List[str] = []
    enrolled: List[str] = []
    temporary_password: Optional[str] = None


class ImportResult(BaseModel):
    dry_run: bool
    total_rows: int
    created: int
    skipped: int
    errors: int
    rows: List[ImportRow]


class RegisterInstitution(BaseModel):
    institution_name: str
    admin_email: str
    admin_password: str
    admin_first_name: Optional[str] = None
    admin_last_name: Optional[str] = None
    contact_email: Optional[str] = None
    timezone: str = "UTC"


class RegisterInstitutionResult(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    must_change_password: bool = False
    is_platform_admin: bool = False
    institution: InstitutionBrief
