import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, joinedload

from app.models.course import Course as CourseModel
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.models.user import User as UserModel
from app.schemas.course_upload import CourseUploadCreate, CourseUploadUpdate
from app.utils.constant.globals import UserRole


async def get_course_upload_by_id(db: Session, upload_id: int):
    """Get a course upload by its ID"""
    db_upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == upload_id).first()
    if db_upload is None:
        raise HTTPException(status_code=404, detail="Course upload not found")
    return db_upload


async def get_course_upload_with_details(db: Session, upload_id: int):
    """Get a course upload with course and uploader details"""
    db_upload = (
        db.query(CourseUploadModel)
        .options(
            joinedload(CourseUploadModel.course),
            joinedload(CourseUploadModel.uploader)
        )
        .filter(CourseUploadModel.id == upload_id)
        .first()
    )
    if db_upload is None:
        raise HTTPException(status_code=404, detail="Course upload not found")
    return db_upload


async def save_uploaded_file(file: UploadFile, course_id: int, upload_id: int) -> str:
    """Save uploaded file to disk and return the location"""
    # Get the backend directory (parent of app directory)
    # __file__ is at backend/app/api/functions/course_upload.py
    # .parent = backend/app/api/functions/
    # .parent.parent = backend/app/api/
    # .parent.parent.parent = backend/app/
    # .parent.parent.parent.parent = backend/
    backend_dir = Path(__file__).parent.parent.parent.parent
    # Create directory if it doesn't exist: backend/data/course_uploads/{course_id}
    upload_dir = backend_dir / "data" / "course_uploads" / str(course_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    
    # Get file extension
    file_extension = Path(file.filename).suffix if file.filename else ""
    
    # Create file path: data/course_uploads/{course_id}/{upload_id}{extension}
    file_path = upload_dir / f"{upload_id}{file_extension}"
    
    # Read file content
    content = await file.read()
    
    # Write file to disk
    with open(file_path, "wb") as buffer:
        buffer.write(content)
    
    # Reset file pointer for potential reuse
    await file.seek(0)
    
    # Return relative path from backend directory as string
    return str(file_path.relative_to(backend_dir))


async def create_course_upload(
    db: Session, 
    upload: CourseUploadCreate, 
    uploader_id: int,
    file: UploadFile
):
    """Create a new course upload with file"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == upload.course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Verify uploader exists
    uploader = db.query(UserModel).filter(UserModel.id == uploader_id).first()
    if uploader is None:
        raise HTTPException(status_code=404, detail="Uploader not found")
    
    # Create the upload record first to get the ID
    new_upload = CourseUploadModel(
        course_id=upload.course_id,
        uploader_id=uploader_id,
        upload_time=datetime.now(timezone.utc),
        access_role=upload.access_role,
        name=upload.name,
        location="",  # Will be updated after file is saved
        is_course_material=upload.is_course_material,
        material_date=upload.material_date,
    )
    db.add(new_upload)
    db.commit()
    db.refresh(new_upload)
    
    # Now save the file using the upload ID
    try:
        file_location = await save_uploaded_file(file, upload.course_id, new_upload.id)
        
        # Update the location in the database
        new_upload.location = file_location
        db.add(new_upload)
        db.commit()
        db.refresh(new_upload)
        
        return new_upload
    except Exception as e:
        # If file save fails, delete the database entry
        db.delete(new_upload)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")


def get_all_course_uploads(db: Session, skip: int, limit: int):
    """Get all course uploads with pagination"""
    return db.query(CourseUploadModel).offset(skip).limit(limit).all()


def get_all_course_uploads_with_details(db: Session, skip: int, limit: int):
    """Get all course uploads with course and uploader details"""
    return (
        db.query(CourseUploadModel)
        .options(
            joinedload(CourseUploadModel.course),
            joinedload(CourseUploadModel.uploader)
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_uploads_by_course(db: Session, course_id: int, skip: int, limit: int):
    """Get all uploads for a specific course"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    return (
        db.query(CourseUploadModel)
        .options(
            joinedload(CourseUploadModel.uploader)
        )
        .filter(CourseUploadModel.course_id == course_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_course_materials(db: Session, course_id: int, skip: int, limit: int):
    """Get course materials (is_course_material=True) for a specific course"""
    # Verify course exists
    course = db.query(CourseModel).filter(CourseModel.id == course_id).first()
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    
    return (
        db.query(CourseUploadModel)
        .options(
            joinedload(CourseUploadModel.uploader)
        )
        .filter(
            CourseUploadModel.course_id == course_id,
            CourseUploadModel.is_course_material == True
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_uploads_by_uploader(db: Session, uploader_id: int, skip: int, limit: int):
    """Get all uploads by a specific user"""
    return (
        db.query(CourseUploadModel)
        .options(
            joinedload(CourseUploadModel.course)
        )
        .filter(CourseUploadModel.uploader_id == uploader_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def filter_uploads_by_role(db_uploads, user_role: UserRole):
    """Filter uploads based on user role and upload access_role"""
    accessible_uploads = []
    
    for upload in db_uploads:
        # If upload access_role is STUDENT, everyone can view
        if upload.access_role == UserRole.STUDENT:
            accessible_uploads.append(upload)
        # If upload access_role is FACULTY or ADMIN, only FACULTY/ADMIN can view
        elif upload.access_role in [UserRole.FACULTY, UserRole.ADMIN]:
            if user_role in [UserRole.FACULTY, UserRole.ADMIN]:
                accessible_uploads.append(upload)
    
    return accessible_uploads


def get_accessible_uploads_for_user(
    db: Session, 
    course_id: int, 
    user_role: UserRole, 
    skip: int, 
    limit: int
):
    """Get uploads accessible to a user based on their role"""
    # Get all uploads for the course
    all_uploads = get_uploads_by_course(db, course_id, 0, 10000)  # Get all, no limit
    
    # Filter based on role
    accessible_uploads = filter_uploads_by_role(all_uploads, user_role)
    
    # Apply pagination
    return accessible_uploads[skip:skip + limit]


async def update_course_upload(db: Session, upload_id: int, upload: CourseUploadUpdate):
    """Update a course upload"""
    db_upload = await get_course_upload_by_id(db, upload_id)
    
    updated_data = upload.model_dump(exclude_unset=True)
    for key, value in updated_data.items():
        setattr(db_upload, key, value)
    
    db.add(db_upload)
    db.commit()
    db.refresh(db_upload)
    return db_upload


async def delete_course_upload(db: Session, upload_id: int):
    """Delete a course upload and its file from disk (hard delete)"""
    db_upload = await get_course_upload_by_id(db, upload_id)
    
    # Delete file from disk if it exists
    if db_upload.location:
        from pathlib import Path
        # Get the backend directory (same as in save_uploaded_file)
        backend_dir = Path(__file__).parent.parent.parent.parent
        # The location is stored as relative path from backend directory
        file_path = backend_dir / db_upload.location
        if file_path.exists():
            try:
                file_path.unlink()
            except Exception as e:
                print(f"Failed to delete file {db_upload.location}: {e}")
    
    # Delete the upload record
    db.delete(db_upload)
    db.commit()
    return {"msg": f"Course upload '{db_upload.id}' deleted successfully"}

