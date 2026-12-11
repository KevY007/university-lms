"""
Weekly roadmap CRUD + AI outline parsing endpoints.

Routes (all under no prefix — included in main_router with no prefix like course_objective):
  POST  /courses/{course_id}/parse-outline/       ← upload outline, get CLOs + roadmap preview
  GET   /courses/{course_id}/roadmap/             ← list saved roadmap
  POST  /courses/{course_id}/roadmap/bulk/        ← save/replace all weeks
  PATCH /courses/{course_id}/roadmap/{week_id}/   ← update single week
  DELETE /courses/{course_id}/roadmap/{week_id}/  ← delete single week
  DELETE /courses/{course_id}/roadmap/            ← clear entire roadmap
"""
from typing import Annotated, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.core import course_access
from app.core.dependencies import get_db
from app.models.weekly_roadmap import WeeklyRoadmap as RoadmapModel
from app.schemas.weekly_roadmap import (
    BulkSaveRoadmapRequest,
    OutlineParseResponse,
    WeeklyRoadmapCreate,
    WeeklyRoadmapResponse,
    WeeklyRoadmapUpdate,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


# ── Parse outline ──────────────────────────────────────────────────────────────

@router.post("/courses/{course_id}/parse-outline/", response_model=OutlineParseResponse)
async def parse_course_outline(
    course_id: int,
    file: UploadFile = File(None, description="PDF or DOCX course outline"),
    text: str = Form(None, description="Raw text outline (alternative to file)"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Admin-only. Upload a course outline (PDF/DOCX) or paste raw text.
    Returns AI-extracted CLOs and weekly roadmap — does NOT save anything.
    Admin reviews and then calls bulk-save endpoints.
    """
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Admin/Faculty only")

    course = await course_functions.get_course_by_id(db, course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    # ── Extract text ──────────────────────────────────────────────────────────
    outline_text = ""

    if file and file.filename:
        raw = await file.read()
        fname = (file.filename or "").lower()
        try:
            from app.utils.outline_parser import extract_text_from_docx, extract_text_from_pdf
            if fname.endswith(".pdf"):
                outline_text = extract_text_from_pdf(raw)
            elif fname.endswith(".docx") or fname.endswith(".doc"):
                outline_text = extract_text_from_docx(raw)
            else:
                # Try as UTF-8 plain text
                outline_text = raw.decode("utf-8", errors="replace")
        except Exception as e:
            raise HTTPException(422, f"Could not extract text from file: {e}")

    elif text:
        outline_text = text.strip()

    if not outline_text:
        raise HTTPException(422, "Provide either a file upload or raw text")

    # ── Call LLM ─────────────────────────────────────────────────────────────
    try:
        from fastapi.concurrency import run_in_threadpool
        from app.core import llm
        from app.core.ai_access import enforce_ai_access
        from app.utils.outline_parser import parse_outline
        enforce_ai_access(db, current_user, "generate")
        result = await run_in_threadpool(parse_outline, outline_text)
    except HTTPException:
        raise
    except llm.LLMError as e:
        raise llm.to_http_exception(e)
    except Exception as e:
        raise HTTPException(500, f"AI parsing failed: {e}")

    return OutlineParseResponse(
        clos=result["clos"],
        roadmap=result["roadmap"],
        raw_text_length=len(outline_text),
    )


# ── Roadmap CRUD ───────────────────────────────────────────────────────────────

@router.get("/courses/{course_id}/roadmap/", response_model=List[WeeklyRoadmapResponse])
async def get_roadmap(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    course = await course_functions.get_course_by_id(db, course_id)
    course_access.require_course_member(db, current_user, course)
    return (
        db.query(RoadmapModel)
        .filter(RoadmapModel.course_id == course_id)
        .order_by(RoadmapModel.week_number)
        .all()
    )


@router.post("/courses/{course_id}/roadmap/bulk/", response_model=List[WeeklyRoadmapResponse])
async def bulk_save_roadmap(
    course_id: int,
    body: BulkSaveRoadmapRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Save (and optionally replace) the full roadmap for a course."""
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Admin/Faculty only")

    course = await course_functions.get_course_by_id(db, course_id)
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(403, "Not your course")

    if body.replace:
        db.query(RoadmapModel).filter(RoadmapModel.course_id == course_id).delete()

    rows = []
    for week in body.weeks:
        row = RoadmapModel(
            course_id=course_id,
            week_number=week.week_number,
            topic=week.topic,
            objectives=week.objectives,
            notes=week.notes,
        )
        db.add(row)
        rows.append(row)

    db.commit()
    for r in rows:
        db.refresh(r)
    return rows


@router.patch("/courses/{course_id}/roadmap/{week_id}/", response_model=WeeklyRoadmapResponse)
async def update_roadmap_week(
    course_id: int,
    week_id: int,
    body: WeeklyRoadmapUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Admin/Faculty only")

    week = db.query(RoadmapModel).filter(
        RoadmapModel.id == week_id,
        RoadmapModel.course_id == course_id,
    ).first()
    if not week:
        raise HTTPException(404, "Week not found")

    course = await course_functions.get_course_by_id(db, course_id)
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(403, "Not your course")

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(week, field, value)
    db.commit()
    db.refresh(week)
    return week


@router.delete("/courses/{course_id}/roadmap/{week_id}/")
async def delete_roadmap_week(
    course_id: int,
    week_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Admin/Faculty only")

    week = db.query(RoadmapModel).filter(
        RoadmapModel.id == week_id,
        RoadmapModel.course_id == course_id,
    ).first()
    if not week:
        raise HTTPException(404, "Week not found")

    db.delete(week)
    db.commit()
    return {"detail": "Deleted"}


@router.delete("/courses/{course_id}/roadmap/")
async def clear_roadmap(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(403, "Admin only")
    db.query(RoadmapModel).filter(RoadmapModel.course_id == course_id).delete()
    db.commit()
    return {"detail": "Roadmap cleared"}
