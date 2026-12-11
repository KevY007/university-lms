"""
API router for forensics settings configuration
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timezone

from app.core.addons import HANDWRITING_VERIFICATION, require_addon
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.api.functions import auth as auth_functions
from app.models import ForensicsSettings, User
from app.schemas.handwriting_forensics import (
    ForensicsSettings as ForensicsSettingsSchema,
    ForensicsSettingsUpdate,
)
from app.utils.audit import log_audit
from app.utils.constant.globals import UserRole

# One settings row per institution (created lazily). Part of the handwriting verification add-on.
router = APIRouter(
    prefix="/forensics-settings",
    tags=["Forensics Settings"],
    dependencies=[Depends(require_addon(HANDWRITING_VERIFICATION))],
)


def _get_or_create_settings(db: Session) -> ForensicsSettings:
    """This institution's settings row (the session is tenant-scoped), created lazily with the
    defaults; a concurrent first read that loses the race re-reads the winner's row."""
    settings = db.query(ForensicsSettings).first()
    if settings is None:
        settings = ForensicsSettings(
            plagiarism_threshold=0.85,
            writer_verification_threshold=0.60,
            writer_flag_threshold=0.35,
            auto_analyze_on_submission=True,
            require_baseline_samples=True,
            min_baseline_samples=3,
        )
        db.add(settings)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            settings = db.query(ForensicsSettings).first()
        else:
            db.refresh(settings)
    return settings


def _audit(user: User, name: str, details=None) -> None:
    log_audit(
        user_id=user.id, user_email=user.email, user_role=str(user.role),
        action="UPDATE", resource_type="FORENSICS_SETTINGS", resource_name=name, details=details,
    )


@router.get("/", response_model=ForensicsSettingsSchema)
async def get_forensics_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.FACULTY, UserRole.ADMIN]))
):
    """
    Get current forensics settings
    
    Returns the current system settings for forensic analysis.
    If no settings exist, returns default values.
    """
    return _get_or_create_settings(db)


@router.put("/", response_model=ForensicsSettingsSchema)
async def update_forensics_settings(
    settings_update: ForensicsSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.ADMIN]))
):
    """
    Update forensics settings (Admin only)
    
    Allows admins to configure thresholds and feature flags for
    the forensic analysis system.
    
    **Thresholds:**
    - plagiarism_threshold: Similarity score above this value triggers plagiarism flag
    - writer_verification_threshold: Similarity score above this value marks as verified
    - writer_flag_threshold: Similarity score below this value triggers fraud flag
    
    **Feature Flags:**
    - auto_analyze_on_submission: Automatically run forensic analysis on new submissions
    - require_baseline_samples: Require students to enroll baseline samples
    - min_baseline_samples: Minimum number of baseline samples required for enrollment
    """
    # Get this institution's settings (created with the defaults on first use)
    settings = _get_or_create_settings(db)
    
    # Update fields if provided
    update_data = settings_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(settings, field, value)
    
    # Set audit fields
    settings.updated_by = current_user.id
    settings.updated_at = datetime.now(timezone.utc)
    
    try:
        db.commit()
        db.refresh(settings)
        _audit(current_user, "Forensics settings updated", {k: float(v) if hasattr(v, "as_tuple") else v for k, v in update_data.items()})
        return settings
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update settings: {str(e)}"
        )


@router.post("/reset/", response_model=ForensicsSettingsSchema)
async def reset_forensics_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleChecker([UserRole.ADMIN]))
):
    """
    Reset forensics settings to defaults (Admin only)
    
    Resets all settings to their default values:
    - plagiarism_threshold: 0.85
    - writer_verification_threshold: 0.60
    - writer_flag_threshold: 0.35
    - auto_analyze_on_submission: True
    - require_baseline_samples: True
    - min_baseline_samples: 3
    """
    settings = _get_or_create_settings(db)

    # Reset to defaults
    settings.plagiarism_threshold = 0.85
    settings.writer_verification_threshold = 0.60
    settings.writer_flag_threshold = 0.35
    settings.auto_analyze_on_submission = True
    settings.require_baseline_samples = True
    settings.min_baseline_samples = 3
    settings.updated_by = current_user.id
    settings.updated_at = datetime.now(timezone.utc)
    
    db.commit()
    db.refresh(settings)
    _audit(current_user, "Forensics settings reset to defaults")
    return settings
