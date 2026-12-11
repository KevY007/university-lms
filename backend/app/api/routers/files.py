from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core import course_access
from app.core.dependencies import get_db
from app.core.storage import get_storage, key_institution
from app.models.course_upload import CourseUpload

router = APIRouter(prefix="/api/files", tags=["files"])

BASE_DATA_DIR = Path("data")

_optional_bearer = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

_media_types = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _owns(db: Session, institution_id: int, file_path: str) -> bool:
    """A stored file belongs to the caller's institution when its key carries their ``i<id>/``
    prefix, or (for keys written before multi-institution support) when one of the caller's own
    uploads points at it."""
    prefix_owner = key_institution(file_path)
    if prefix_owner is not None:
        return prefix_owner == institution_id
    normalized = file_path.replace("\\", "/").lstrip("/")
    variants = {normalized, f"data/{normalized}"}
    if normalized.startswith("data/"):
        variants.add(normalized[len("data/"):])
    return db.query(CourseUpload.id).filter(CourseUpload.location.in_(variants)).first() is not None


@router.get("/{file_path:path}")
async def serve_file(
    file_path: str,
    request: Request,
    token: Optional[str] = Query(None, description="Bearer token, for <img>/<video> sources"),
    header_token: Optional[str] = Depends(_optional_bearer),
    db: Session = Depends(get_db),
):
    """Serve a stored file to a signed-in member of the institution that owns it.

    If the active storage provider supports signed URLs (e.g. Supabase), the browser is redirected
    to a short-lived signed URL; otherwise the local file is streamed."""
    raw = header_token or token
    if not raw:
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    user = await auth_functions.verify_token(raw, db)
    if not _owns(db, user.institution_id, file_path):
        raise HTTPException(status_code=404, detail="File not found")
    # Same institution is not enough: students must not reach each other's submissions or baselines,
    # and teachers only reach their own courses' files (ids in the keys are easy to guess).
    if not course_access.can_read_stored_key(db, user, file_path):
        raise HTTPException(status_code=404, detail="File not found")

    storage = get_storage()

    if signed_url := storage.get_signed_url(file_path):
        return RedirectResponse(url=signed_url, status_code=307)

    try:
        # LocalStorage.resolve() knows both layouts: uploads under data/ and keys written at the
        # storage root (e.g. handwriting baselines), so use it instead of joining paths here.
        full_path = storage.resolve(file_path)
        if full_path is None:
            raise HTTPException(status_code=404, detail="File not found")
        root = Path(getattr(storage, "_base", BASE_DATA_DIR)).resolve()
        if not full_path.resolve().is_relative_to(root):
            raise HTTPException(status_code=403, detail="Access denied")
        if not full_path.exists() or not full_path.is_file():
            raise HTTPException(status_code=404, detail="File not found")

        media_type = _media_types.get(full_path.suffix.lower(), "application/octet-stream")
        return FileResponse(path=str(full_path), media_type=media_type, filename=full_path.name)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Error serving file")
