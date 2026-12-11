"""Unauthenticated endpoints: platform config and institution branding for the login page."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.functions import institution as inst_fn
from app.api.functions import user as user_functions
from app.core.dependencies import get_db
from app.core.storage import get_storage
from app.core.tenancy import unscoped
from app.core.throttle import enforce_ip_limit
from app.models.institution import Institution
from app.schemas.institution import InstitutionPublic, PublicConfig

router = APIRouter()


@router.get("/config", response_model=PublicConfig)
async def public_config(db: Session = Depends(get_db)):
    with unscoped(db):
        return {"signup_enabled": inst_fn.signup_enabled(db)}


def _active_institution(db: Session, slug: str) -> Institution:
    with unscoped(db):
        inst = db.query(Institution).filter(Institution.slug == slug.strip().lower()).first()
    if inst is None or not inst.is_active:
        raise HTTPException(status_code=404, detail="Institution not found")
    return inst


@router.get("/institutions/{slug}", response_model=InstitutionPublic)
async def public_institution(slug: str, request: Request, db: Session = Depends(get_db)):
    """Name and logo only, for a branded login page. Nothing else is exposed."""
    enforce_ip_limit(request, "public-institution", 120)
    inst = _active_institution(db, slug)
    return {"name": inst.name, "slug": inst.slug, "logo_url": user_functions.logo_url(inst)}


@router.get("/institutions/{slug}/logo")
async def public_institution_logo(slug: str, request: Request, db: Session = Depends(get_db)):
    enforce_ip_limit(request, "public-institution", 120)
    inst = _active_institution(db, slug)
    if not inst.logo_key:
        raise HTTPException(status_code=404, detail="No logo")
    storage = get_storage()
    if signed := storage.get_signed_url(inst.logo_key, expires_in=3600):
        return RedirectResponse(url=signed, status_code=307)
    path = storage.resolve(inst.logo_key)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="No logo")
    media = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=3600"})
