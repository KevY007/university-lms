from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from pathlib import Path

from app.core.storage import get_storage

router = APIRouter(prefix="/api/files", tags=["files"])

BASE_DATA_DIR = Path("data")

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


@router.get("/{file_path:path}")
async def serve_file(file_path: str):
    """Serve files from storage.

    If the active storage provider supports signed URLs (e.g. Supabase),
    redirect the browser to the signed URL. Otherwise stream the local file.
    """
    storage = get_storage()

    if signed_url := storage.get_signed_url(file_path):
        return RedirectResponse(url=signed_url, status_code=307)

    try:
        full_path = BASE_DATA_DIR / file_path
        if not full_path.resolve().is_relative_to(BASE_DATA_DIR.resolve()):
            raise HTTPException(status_code=403, detail="Access denied")
        if not full_path.exists() or not full_path.is_file():
            raise HTTPException(status_code=404, detail="File not found")

        media_type = _media_types.get(full_path.suffix.lower(), "application/octet-stream")
        return FileResponse(path=str(full_path), media_type=media_type, filename=full_path.name)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error serving file: {str(e)}")
