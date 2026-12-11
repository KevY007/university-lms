from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.api.functions import course_upload as upload_functions

from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.core.storage import get_storage
from app.schemas.pagination import PaginationParams
from app.schemas.course_upload import (
    CourseUpload,
    CourseUploadCreate,
    CourseUploadUpdate,
    CourseUploadWithDetails,
)
from app.utils.constant.globals import UserRole, get_mime_type

router = APIRouter()


# ── helpers ─────────────────────────────────────────────────────────────────

def _check_download_access(current_user, upload, course, db: Session):
    """Raise 403 if current_user cannot access the file."""
    if current_user.role == UserRole.ADMIN:
        return
    if current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id:
        return
    if current_user.role == UserRole.STUDENT:
        if not course_functions.can_view_course_timeline(db, current_user.id, course):
            raise HTTPException(403, "Must be enrolled to access this file")
        return
    if upload.access_role != UserRole.STUDENT:
        raise HTTPException(403, "Insufficient permissions")


# ── endpoints ────────────────────────────────────────────────────────────────

@router.post("/", response_model=CourseUpload)
async def create_course_upload(
    background_tasks: BackgroundTasks,
    course_id: int = Form(...),
    access_role: str = Form("Student"),
    file: UploadFile = File(...),
    is_course_material: bool = Form(False),
    material_date: str = Form(None),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new course upload with file.
    
    - Course materials: Admin or course instructor only
    - Non-material uploads: students can upload for accessible courses (used by assignment submissions)
    """
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)

    is_admin = current_user.role == UserRole.ADMIN
    is_instructor = current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id

    if is_course_material:
        if not (is_admin or is_instructor):
            raise HTTPException(403, "Only the course instructor or an admin can upload materials")
    else:
        # Non-material uploads (chatroom attachments, assignment submissions)
        if not (is_admin or is_instructor):
            if current_user.role == UserRole.FACULTY:
                pass  # any faculty member can attach files
            elif current_user.role == UserRole.STUDENT:
                if not course_functions.can_view_course_timeline(db, current_user.id, course):
                    raise HTTPException(403, "Must be enrolled in this course to upload files")
            else:
                raise HTTPException(403, "Access denied")

    try:
        role_enum = UserRole(access_role)
    except ValueError:
        raise HTTPException(400, f"Invalid access_role. Must be one of: {[r.value for r in UserRole]}")

    parsed_material_date = None
    if material_date:
        try:
            from datetime import datetime
            parsed_material_date = datetime.fromisoformat(material_date.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            raise HTTPException(400, "Invalid material_date format. Use ISO datetime string.")

    upload_data = CourseUploadCreate(
        course_id=course_id,
        access_role=role_enum,
        name=file.filename or "unnamed_file",
        location="",
        is_course_material=is_course_material,
        material_date=parsed_material_date,
    )
    upload = await upload_functions.create_course_upload(db, upload_data, current_user.id, file)

    # Build persistent embeddings for PDF course materials in background
    if is_course_material and upload.name.lower().endswith(".pdf"):
        resolved = get_storage().resolve(upload.location)
        if resolved and resolved.exists():
            from app.utils.embedding_store import build_and_save
            background_tasks.add_task(build_and_save, upload.id, str(resolved), upload.name)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPLOAD", resource_type="UPLOAD", resource_id=upload.id,
        resource_name=upload.name, course_id=course_id,
        details={"is_course_material": is_course_material, "access_role": access_role},
    )
    return upload


@router.get("/", response_model=list[CourseUploadWithDetails])
async def get_all_course_uploads(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(403, "Only admins can view all uploads")
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_all_course_uploads_with_details(db, skip, pagination.size)


@router.get("/course/{course_id}/", response_model=list[CourseUploadWithDetails])
async def get_course_uploads(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    await course_functions.get_course_by_id(db, course_id)
    skip = (pagination.page - 1) * pagination.size
    if current_user.role == UserRole.ADMIN:
        return upload_functions.get_uploads_by_course(db, course_id, skip, pagination.size)
    return upload_functions.get_accessible_uploads_for_user(db, course_id, current_user.role, skip, pagination.size)


@router.get("/course/{course_id}/materials/", response_model=list[CourseUploadWithDetails])
async def get_course_materials(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    course = await course_functions.get_course_by_id(db, course_id)

    can_view = (
        current_user.role == UserRole.ADMIN
        or (current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id)
        or (current_user.role == UserRole.STUDENT and course_functions.can_view_course_timeline(db, current_user.id, course))
    )
    if not can_view:
        raise HTTPException(403, "You must be enrolled in this course to view materials")

    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_course_materials(db, course_id, skip, pagination.size)


@router.get("/my-uploads/", response_model=list[CourseUploadWithDetails])
async def get_my_uploads(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_uploads_by_uploader(db, current_user.id, skip, pagination.size)


@router.get("/user/{user_id}/", response_model=list[CourseUploadWithDetails])
async def get_user_uploads(
    user_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(403, "Can only view your own uploads")
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_uploads_by_uploader(db, user_id, skip, pagination.size)


@router.get("/{upload_id}/", response_model=CourseUploadWithDetails)
async def get_course_upload_by_id(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    if current_user.role == UserRole.ADMIN:
        return upload
    if upload.access_role == UserRole.STUDENT:
        return upload
    if upload.access_role in [UserRole.FACULTY, UserRole.ADMIN]:
        if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
            raise HTTPException(403, "You don't have permission to access this upload")
        return upload
    raise HTTPException(403, "Access denied")


@router.get("/{upload_id}/download/", response_class=FileResponse)
async def download_course_upload(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    course = await course_functions.get_course_by_id(db, upload.course_id)
    _check_download_access(current_user, upload, course, db)

    storage = get_storage()
    if signed_url := storage.get_signed_url(upload.location):
        return RedirectResponse(url=signed_url, status_code=307)

    file_path = storage.resolve(upload.location)
    if not file_path or not file_path.exists():
        raise HTTPException(404, "File not found on server")

    return FileResponse(path=file_path, filename=upload.name, media_type="application/octet-stream")


@router.get("/{upload_id}/stream/")
async def stream_media(
    upload_id: int,
    request: Request,
    token: str = Query(..., description="Bearer token for auth"),
    db: Session = Depends(get_db),
):
    """
    Authenticated media streaming with HTTP range-request support.
    Token passed as query param so <video>/<audio>/<img> src works natively.
    For cloud storage: swap LocalStorageProvider → provider that returns a signed-URL
    redirect here without changing any other code.
    """
    current_user = await auth_functions.verify_token(token=token, db=db)

    upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    course = await course_functions.get_course_by_id(db, upload.course_id)
    _check_download_access(current_user, upload, course, db)

    storage = get_storage()
    if signed_url := storage.get_signed_url(upload.location):
        return RedirectResponse(url=signed_url, status_code=307)

    file_path = storage.resolve(upload.location)
    if not file_path or not file_path.exists():
        raise HTTPException(404, "File not found on server")

    mime = get_mime_type(upload.name)
    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    if range_header:
        try:
            unit, ranges = range_header.split("=")
            start_str, end_str = ranges.split("-")
            start = int(start_str)
            end = int(end_str) if end_str else file_size - 1
        except (ValueError, AttributeError):
            raise HTTPException(416, "Invalid Range header")

        end = min(end, file_size - 1)
        chunk_size = end - start + 1

        def iter_range():
            with open(file_path, "rb") as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = f.read(min(65536, remaining))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return StreamingResponse(
            iter_range(),
            status_code=206,
            media_type=mime,
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
            },
        )

    return FileResponse(
        path=file_path,
        media_type=mime,
        headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
    )


@router.patch(
    "/{upload_id}/",
    response_model=CourseUpload,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def update_course_upload(
    upload_id: int,
    upload: CourseUploadUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    db_upload = await upload_functions.get_course_upload_by_id(db, upload_id)
    if current_user.role != UserRole.ADMIN and db_upload.uploader_id != current_user.id:
        raise HTTPException(403, "Can only modify your own uploads")
    return await upload_functions.update_course_upload(db, upload_id, upload)


@router.delete(
    "/{upload_id}/",
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def delete_course_upload(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    db_upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    upload_name = db_upload.name
    upload_course_id = db_upload.course_id

    if current_user.role == UserRole.ADMIN:
        result = await upload_functions.delete_course_upload(db, upload_id)
    elif current_user.role == UserRole.FACULTY:
        if (db_upload.course and db_upload.course.instructor_id == current_user.id) or db_upload.uploader_id == current_user.id:
            result = await upload_functions.delete_course_upload(db, upload_id)
        else:
            raise HTTPException(403, "Insufficient permissions to delete this upload")
    else:
        raise HTTPException(403, "Insufficient permissions to delete this upload")

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="UPLOAD", resource_id=upload_id,
        resource_name=upload_name, course_id=upload_course_id,
    )
    return result
