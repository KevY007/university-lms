from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, joinedload

from app.models.course import Course as CourseModel
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.models.user import User as UserModel
from app.schemas.course_upload import CourseUploadCreate, CourseUploadUpdate
from app.utils.constant.globals import UserRole, detect_media_type
from app.core.storage import get_storage


async def get_course_upload_by_id(db: Session, upload_id: int):
    db_upload = db.query(CourseUploadModel).filter(CourseUploadModel.id == upload_id).first()
    if db_upload is None:
        raise HTTPException(status_code=404, detail="Course upload not found")
    return db_upload


async def get_course_upload_with_details(db: Session, upload_id: int):
    db_upload = (
        db.query(CourseUploadModel)
        .options(joinedload(CourseUploadModel.course), joinedload(CourseUploadModel.uploader))
        .filter(CourseUploadModel.id == upload_id)
        .first()
    )
    if db_upload is None:
        raise HTTPException(status_code=404, detail="Course upload not found")
    return db_upload


async def create_course_upload(
    db: Session,
    upload: CourseUploadCreate,
    uploader_id: int,
    file: UploadFile,
):
    if db.query(CourseModel).filter(CourseModel.id == upload.course_id).first() is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if db.query(UserModel).filter(UserModel.id == uploader_id).first() is None:
        raise HTTPException(status_code=404, detail="Uploader not found")

    media_type = detect_media_type(file.filename or "").value  # store plain string: "video", "audio", etc.

    new_upload = CourseUploadModel(
        course_id=upload.course_id,
        uploader_id=uploader_id,
        upload_time=datetime.now(timezone.utc),
        access_role=upload.access_role,
        name=upload.name,
        location="",
        is_course_material=upload.is_course_material,
        material_date=upload.material_date,
        media_type=media_type,
    )
    db.add(new_upload)
    db.commit()
    db.refresh(new_upload)

    try:
        storage = get_storage()
        location = await storage.save(file, upload.course_id, new_upload.id, institution_id=new_upload.institution_id)
        new_upload.location = location
        db.add(new_upload)
        db.commit()
        db.refresh(new_upload)
        return new_upload
    except Exception as e:
        db.delete(new_upload)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")


def get_all_course_uploads(db: Session, skip: int, limit: int):
    return db.query(CourseUploadModel).offset(skip).limit(limit).all()


def get_all_course_uploads_with_details(db: Session, skip: int, limit: int):
    return (
        db.query(CourseUploadModel)
        .options(joinedload(CourseUploadModel.course), joinedload(CourseUploadModel.uploader))
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_uploads_by_course(db: Session, course_id: int, skip: int, limit: int):
    if db.query(CourseModel).filter(CourseModel.id == course_id).first() is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return (
        db.query(CourseUploadModel)
        .options(joinedload(CourseUploadModel.uploader))
        .filter(CourseUploadModel.course_id == course_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_course_materials(db: Session, course_id: int, skip: int, limit: int):
    if db.query(CourseModel).filter(CourseModel.id == course_id).first() is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return (
        db.query(CourseUploadModel)
        .options(joinedload(CourseUploadModel.uploader))
        .filter(
            CourseUploadModel.course_id == course_id,
            CourseUploadModel.is_course_material == True,
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_uploads_by_uploader(db: Session, uploader_id: int, skip: int, limit: int):
    return (
        db.query(CourseUploadModel)
        .options(joinedload(CourseUploadModel.course))
        .filter(CourseUploadModel.uploader_id == uploader_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


def filter_uploads_by_role(db_uploads, user_role: UserRole):
    return [
        u for u in db_uploads
        if u.access_role == UserRole.STUDENT
        or (u.access_role in [UserRole.FACULTY, UserRole.ADMIN] and user_role in [UserRole.FACULTY, UserRole.ADMIN])
    ]


def get_accessible_uploads_for_user(db: Session, course_id: int, user_role: UserRole, skip: int, limit: int):
    all_uploads = get_uploads_by_course(db, course_id, 0, 10000)
    accessible = filter_uploads_by_role(all_uploads, user_role)
    return accessible[skip:skip + limit]


async def update_course_upload(db: Session, upload_id: int, upload: CourseUploadUpdate):
    db_upload = await get_course_upload_by_id(db, upload_id)
    for key, value in upload.model_dump(exclude_unset=True).items():
        setattr(db_upload, key, value)
    db.add(db_upload)
    db.commit()
    db.refresh(db_upload)
    return db_upload


async def delete_course_upload(db: Session, upload_id: int):
    db_upload = await get_course_upload_by_id(db, upload_id)
    if db_upload.location:
        get_storage().delete(db_upload.location)
    db.delete(db_upload)
    db.commit()
    return {"msg": f"Course upload '{db_upload.id}' deleted successfully"}


def get_course_pdf_uploads(db: Session, course_id: int) -> list:
    """``[(upload_id, local_pdf_path, file_name)]`` for the PDF materials of a course.

    Resolves through the storage provider so Supabase-backed objects are downloaded
    to a local cache before the RAG loader reads them.
    """
    from app.core.storage import get_storage

    storage = get_storage()
    result = []
    for m in get_course_materials(db, course_id, skip=0, limit=200):
        if not m.name.lower().endswith(".pdf"):
            continue
        key = (m.location or "").replace("\\", "/").lstrip("/")
        if key.startswith("data/"):
            key = key[len("data/"):]
        p = storage.resolve(key)
        if p and p.exists():
            result.append((m.id, str(p), m.name))
    return result
