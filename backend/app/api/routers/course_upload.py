from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.api.functions import course_upload as upload_functions

from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from app.schemas.course_upload import (
    CourseUpload,
    CourseUploadCreate,
    CourseUploadUpdate,
    CourseUploadWithDetails,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


@router.post("/", response_model=CourseUpload)
async def create_course_upload(
    course_id: int = Form(...),
    access_role: str = Form("Student"),
    file: UploadFile = File(...),
    is_course_material: bool = Form(False),
    material_date: str = Form(None),  # ISO format datetime string
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new course upload with file.
    
    - Course materials: Admin or course instructor only
    - Non-material uploads: students can upload for accessible courses (used by assignment submissions)
    """
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    # Check if user has permission to upload.
    is_admin = current_user.role == UserRole.ADMIN
    is_instructor = current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id
    is_student = current_user.role == UserRole.STUDENT

    if is_course_material:
        if not (is_admin or is_instructor):
            raise HTTPException(status_code=403, detail="Only the course instructor or an admin can upload materials")
    else:
        # Allow non-material uploads for assignment submissions:
        # - admin always allowed
        # - instructor allowed for own course
        # - student allowed only if they can view/access this course timeline
        if is_admin:
            pass
        elif is_instructor:
            pass
        elif is_student and course_functions.can_view_course_timeline(db, current_user.id, course):
            # Students can only create student-level uploads
            if access_role != UserRole.STUDENT.value:
                raise HTTPException(status_code=403, detail="Students can only upload student-access files")
        else:
            raise HTTPException(status_code=403, detail="You do not have permission to upload files for this course")
    
    # Validate and convert access_role string to enum
    try:
        role_enum = UserRole(access_role)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid access_role. Must be one of: {[r.value for r in UserRole]}")
    
    # Parse material_date if provided
    parsed_material_date = None
    if material_date:
        try:
            from datetime import datetime
            parsed_material_date = datetime.fromisoformat(material_date.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Invalid material_date format. Use ISO format datetime string.")
    
    # Create upload data
    upload_data = CourseUploadCreate(
        course_id=course_id,
        access_role=role_enum,
        name=file.filename or "unnamed_file",
        location="",  # Will be set after file is saved
        is_course_material=is_course_material,
        material_date=parsed_material_date,
    )
    
    return await upload_functions.create_course_upload(db, upload_data, current_user.id, file)


@router.get("/", response_model=list[CourseUploadWithDetails])
async def get_all_course_uploads(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all course uploads with details (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Only admins can view all uploads")
    
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_all_course_uploads_with_details(db, skip, pagination.size)


@router.get("/course/{course_id}/", response_model=list[CourseUploadWithDetails])
async def get_course_uploads(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get uploads for a specific course with role-based access control"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    # Admin can see all uploads regardless of access_role
    if current_user.role == UserRole.ADMIN:
        skip = (pagination.page - 1) * pagination.size
        return upload_functions.get_uploads_by_course(db, course_id, skip, pagination.size)
    
    # For non-admin users, filter by their role
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_accessible_uploads_for_user(
        db, course_id, current_user.role, skip, pagination.size
    )


@router.get("/course/{course_id}/materials/", response_model=list[CourseUploadWithDetails])
async def get_course_materials(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get course materials for a specific course (accessible to all enrolled users)"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    # Wait, can view timeline?
    can_view = False
    if current_user.role == UserRole.ADMIN:
        can_view = True
    elif current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id:
        can_view = True
    elif current_user.role == UserRole.STUDENT and course_functions.can_view_course_timeline(db, current_user.id, course):
        can_view = True
        
    if not can_view:
        raise HTTPException(
            status_code=403,
            detail="You must be enrolled in this course to view materials"
        )
    
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_course_materials(db, course_id, skip, pagination.size)


@router.get("/my-uploads/", response_model=list[CourseUploadWithDetails])
async def get_my_uploads(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's uploads"""
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_uploads_by_uploader(db, current_user.id, skip, pagination.size)


@router.get("/user/{user_id}/", response_model=list[CourseUploadWithDetails])
async def get_user_uploads(
    user_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get uploads by a specific user (Admin only or own uploads)"""
    # Users can only view their own uploads, or admins can view anyone's
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Can only view your own uploads")
    
    skip = (pagination.page - 1) * pagination.size
    return upload_functions.get_uploads_by_uploader(db, user_id, skip, pagination.size)


@router.get("/{upload_id}/", response_model=CourseUploadWithDetails)
async def get_course_upload_by_id(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific course upload by ID with role-based access control"""
    upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    
    # Admin can access any upload
    if current_user.role == UserRole.ADMIN:
        return upload
    
    # Check if user has access based on upload's access_role
    if upload.access_role == UserRole.STUDENT:
        # Everyone can view student-level uploads
        return upload
    elif upload.access_role in [UserRole.FACULTY, UserRole.ADMIN]:
        # Only faculty and admin can view faculty/admin-level uploads
        if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
            raise HTTPException(status_code=403, detail="You don't have permission to access this upload")
        return upload
    
    raise HTTPException(status_code=403, detail="Access denied")


@router.get("/{upload_id}/download/", response_class=FileResponse)
async def download_course_upload(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Download a course upload file with role-based access control"""
    upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    
    # Check access rights (verify enrollment or same-subject authorized viewing)
    if current_user.role != UserRole.ADMIN:
        # Load course to check enrollment/timeline access
        course = await course_functions.get_course_by_id(db, upload.course_id)
        
        # Instructor of the course can always download
        if current_user.role == UserRole.FACULTY and course.instructor_id == current_user.id:
            pass # Authorized
        elif current_user.role == UserRole.STUDENT:
            if not course_functions.can_view_course_timeline(db, current_user.id, course):
                raise HTTPException(status_code=403, detail="You must be enrolled in this course or studying the same subject to download materials")
        else:
            # Other faculty/guests
            if upload.access_role not in [UserRole.STUDENT]:
                raise HTTPException(status_code=403, detail="You don't have permission to access this upload")
    
    # Check if file exists
    file_path = Path(upload.location)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on server")
    
    return FileResponse(
        path=file_path,
        filename=upload.name,
        media_type='application/octet-stream'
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
    """Update a course upload (Admin or upload owner only)"""
    db_upload = await upload_functions.get_course_upload_by_id(db, upload_id)
    
    # Only admin or the person who uploaded it can modify
    if current_user.role != UserRole.ADMIN and db_upload.uploader_id != current_user.id:
        raise HTTPException(status_code=403, detail="Can only modify your own uploads")
    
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
    """Delete a course upload (Admin, course instructor, or upload owner)"""
    # Load upload with course relationship to check instructor
    db_upload = await upload_functions.get_course_upload_with_details(db, upload_id)
    
    # Admin can always delete
    if current_user.role == UserRole.ADMIN:
        return await upload_functions.delete_course_upload(db, upload_id)
    
    # Faculty can delete if they are the course instructor or the upload owner
    if current_user.role == UserRole.FACULTY:
        # Check if faculty is the instructor of the course
        if db_upload.course and db_upload.course.instructor_id == current_user.id:
            return await upload_functions.delete_course_upload(db, upload_id)
        
        # Or if they uploaded it themselves
        if db_upload.uploader_id == current_user.id:
            return await upload_functions.delete_course_upload(db, upload_id)
    
    raise HTTPException(status_code=403, detail="Insufficient permissions to delete this upload")

