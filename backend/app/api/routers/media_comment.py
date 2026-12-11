"""
YouTube-style comment system for course media uploads.

Routes (no prefix — included in main_router without prefix):
  GET    /uploads/{upload_id}/comments/           list (paginated, sorted)
  POST   /uploads/{upload_id}/comments/           create comment or reply
  PATCH  /comments/{comment_id}/                  edit own comment
  DELETE /comments/{comment_id}/                  soft-delete (admin: hard delete)
  POST   /comments/{comment_id}/like/             toggle like
  POST   /comments/{comment_id}/pin/              toggle pin (faculty/admin)
  POST   /comments/{comment_id}/highlight/        toggle "answered" highlight (faculty/admin)
  POST   /comments/{comment_id}/report/           report comment
  GET    /uploads/{upload_id}/comments/summary/   AI discussion summary
"""
import os
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core import course_access
from app.core.dependencies import get_db
from app.models.course_upload import CourseUpload
from app.models.media_comment import MediaComment, MediaCommentLike, MediaCommentReport
from app.schemas.media_comment import (
    AISummaryResponse,
    CommentCreate,
    CommentResponse,
    CommentsListResponse,
    CommentUpdate,
    ReportCreate,
)
from app.utils.constant.globals import UserRole

router = APIRouter()

PER_PAGE = 20


# ── Helpers ────────────────────────────────────────────────────────────────────

def _build_response(comment: MediaComment, current_user_id: int, db: Session, include_replies: bool = True) -> CommentResponse:
    user_has_liked = db.query(MediaCommentLike).filter(
        MediaCommentLike.comment_id == comment.id,
        MediaCommentLike.user_id == current_user_id,
    ).first() is not None

    reply_count = db.query(MediaComment).filter(
        MediaComment.parent_id == comment.id,
        MediaComment.is_deleted == False,
    ).count()

    replies: List[CommentResponse] = []
    if include_replies and comment.parent_id is None:
        raw_replies = (
            db.query(MediaComment)
            .filter(MediaComment.parent_id == comment.id)
            .order_by(MediaComment.created_at)
            .limit(50)
            .all()
        )
        replies = [_build_response(r, current_user_id, db, include_replies=False) for r in raw_replies]

    content = "[deleted]" if comment.is_deleted else comment.content

    return CommentResponse(
        id=comment.id,
        upload_id=comment.upload_id,
        author_id=comment.author_id,
        parent_id=comment.parent_id,
        content=content,
        is_pinned=comment.is_pinned,
        is_deleted=comment.is_deleted,
        is_highlighted=comment.is_highlighted,
        like_count=comment.like_count,
        author_name=comment.author_name_snap or "Unknown",
        author_role=comment.author_role_snap or "Student",
        user_has_liked=user_has_liked,
        reply_count=reply_count,
        replies=replies,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
    )


def _get_comment_or_404(comment_id: int, db: Session) -> MediaComment:
    comment = db.query(MediaComment).filter(MediaComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "Comment not found")
    return comment


def _upload_course_for(db: Session, upload_id: int, user):
    """The upload's course, if ``user`` may open that file (course member + file visible to them).
    Anyone else gets a plain 404, so comment threads cannot be read or probed by id."""
    upload = db.query(CourseUpload).filter(CourseUpload.id == upload_id).first()
    if upload is None:
        raise HTTPException(404, "File not found")
    return course_access.require_upload_access(db, user, upload)


def _comment_with_course(comment_id: int, db: Session, user, *, manage: bool = False):
    """Load a comment and prove the caller belongs to its course; ``manage`` also needs teacher/admin."""
    comment = _get_comment_or_404(comment_id, db)
    course = _upload_course_for(db, comment.upload_id, user)
    if manage:
        course_access.require_course_manager(db, user, course, detail="Only the course's teacher or an admin can do this")
    return comment, course


# ── List comments ──────────────────────────────────────────────────────────────

@router.get("/uploads/{upload_id}/comments/", response_model=CommentsListResponse)
async def list_comments(
    upload_id: int,
    page: int = Query(1, ge=1),
    sort: str = Query("newest", regex="^(newest|oldest|most_liked)$"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _upload_course_for(db, upload_id, current_user)
    base_q = db.query(MediaComment).filter(
        MediaComment.upload_id == upload_id,
        MediaComment.parent_id == None,  # top-level only
    )

    total = base_q.count()

    if sort == "oldest":
        base_q = base_q.order_by(MediaComment.is_pinned.desc(), MediaComment.created_at.asc())
    elif sort == "most_liked":
        base_q = base_q.order_by(MediaComment.is_pinned.desc(), MediaComment.like_count.desc(), MediaComment.created_at.desc())
    else:  # newest
        base_q = base_q.order_by(MediaComment.is_pinned.desc(), MediaComment.created_at.desc())

    rows = base_q.offset((page - 1) * PER_PAGE).limit(PER_PAGE).all()
    comments = [_build_response(c, current_user.id, db) for c in rows]

    return CommentsListResponse(comments=comments, total=total, page=page, per_page=PER_PAGE)


# ── Create comment / reply ────────────────────────────────────────────────────

@router.post("/uploads/{upload_id}/comments/", response_model=CommentResponse)
async def create_comment(
    upload_id: int,
    body: CommentCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _upload_course_for(db, upload_id, current_user)
    content = body.content.strip()
    if not content:
        raise HTTPException(422, "Content cannot be empty")
    if len(content) > 5000:
        raise HTTPException(422, "Comment too long (max 5000 chars)")

    if body.parent_id:
        parent = db.query(MediaComment).filter(
            MediaComment.id == body.parent_id,
            MediaComment.upload_id == upload_id,
        ).first()
        if not parent:
            raise HTTPException(404, "Parent comment not found")
        if parent.parent_id is not None:
            raise HTTPException(422, "Cannot reply to a reply (max depth 1)")

    name = f"{current_user.first_name} {current_user.last_name}".strip() or current_user.email
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)

    comment = MediaComment(
        upload_id=upload_id,
        author_id=current_user.id,
        parent_id=body.parent_id,
        content=content,
        author_name_snap=name,
        author_role_snap=role,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return _build_response(comment, current_user.id, db)


# ── Edit comment ──────────────────────────────────────────────────────────────

@router.patch("/comments/{comment_id}/", response_model=CommentResponse)
async def edit_comment(
    comment_id: int,
    body: CommentUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    comment = _get_comment_or_404(comment_id, db)

    is_admin = current_user.role == UserRole.ADMIN
    if comment.author_id != current_user.id and not is_admin:
        raise HTTPException(403, "Cannot edit someone else's comment")
    if comment.is_deleted:
        raise HTTPException(422, "Cannot edit a deleted comment")

    content = body.content.strip()
    if not content:
        raise HTTPException(422, "Content cannot be empty")

    comment.content = content
    db.commit()
    db.refresh(comment)
    return _build_response(comment, current_user.id, db)


# ── Delete comment ────────────────────────────────────────────────────────────

@router.delete("/comments/{comment_id}/")
async def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    comment, course = _comment_with_course(comment_id, db, current_user)

    is_admin = current_user.role == UserRole.ADMIN
    is_faculty = course_access.is_course_teacher(current_user, course)

    if comment.author_id == current_user.id or is_admin or is_faculty:
        if is_admin:
            # Hard delete for admin
            db.delete(comment)
        else:
            # Soft delete for author/faculty preserves thread
            comment.is_deleted = True
            comment.content = "[deleted]"
        db.commit()
        return {"detail": "Deleted"}

    raise HTTPException(403, "Cannot delete someone else's comment")


# ── Like (toggle) ─────────────────────────────────────────────────────────────

@router.post("/comments/{comment_id}/like/")
async def toggle_like(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    comment, _course = _comment_with_course(comment_id, db, current_user)

    existing = db.query(MediaCommentLike).filter(
        MediaCommentLike.comment_id == comment_id,
        MediaCommentLike.user_id == current_user.id,
    ).first()

    if existing:
        db.delete(existing)
        comment.like_count = max(0, comment.like_count - 1)
        liked = False
    else:
        db.add(MediaCommentLike(comment_id=comment_id, user_id=current_user.id))
        comment.like_count += 1
        liked = True

    db.commit()
    return {"liked": liked, "like_count": comment.like_count}


# ── Pin (toggle, faculty/admin) ───────────────────────────────────────────────

@router.post("/comments/{comment_id}/pin/")
async def toggle_pin(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Faculty/Admin only")
    comment, _course = _comment_with_course(comment_id, db, current_user, manage=True)
    comment.is_pinned = not comment.is_pinned
    db.commit()
    return {"is_pinned": comment.is_pinned}


# ── Highlight as answered (toggle, faculty/admin) ─────────────────────────────

@router.post("/comments/{comment_id}/highlight/")
async def toggle_highlight(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(403, "Faculty/Admin only")
    comment, _course = _comment_with_course(comment_id, db, current_user, manage=True)
    comment.is_highlighted = not comment.is_highlighted
    db.commit()
    return {"is_highlighted": comment.is_highlighted}


# ── Report ────────────────────────────────────────────────────────────────────

@router.post("/comments/{comment_id}/report/")
async def report_comment(
    comment_id: int,
    body: ReportCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _comment_with_course(comment_id, db, current_user)

    existing = db.query(MediaCommentReport).filter(
        MediaCommentReport.comment_id == comment_id,
        MediaCommentReport.user_id == current_user.id,
    ).first()
    if existing:
        raise HTTPException(409, "Already reported")

    db.add(MediaCommentReport(
        comment_id=comment_id,
        user_id=current_user.id,
        reason=body.reason,
    ))
    db.commit()
    return {"detail": "Reported"}


# ── AI Discussion Summary ─────────────────────────────────────────────────────

@router.get("/uploads/{upload_id}/comments/summary/", response_model=AISummaryResponse)
async def ai_discussion_summary(
    upload_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _upload_course_for(db, upload_id, current_user)
    comments = (
        db.query(MediaComment)
        .filter(MediaComment.upload_id == upload_id, MediaComment.is_deleted == False)
        .order_by(MediaComment.like_count.desc(), MediaComment.created_at.desc())
        .limit(80)
        .all()
    )

    if not comments:
        return AISummaryResponse(summary="No comments yet to summarize.", comment_count=0)

    lines = []
    for c in comments:
        role = c.author_role_snap or "Student"
        name = c.author_name_snap or "Unknown"
        lines.append(f"[{role}] {name}: {c.content[:300]}")

    text_blob = "\n".join(lines)

    prompt = (
        "You are an academic teaching assistant. Below are student and faculty comments on a lecture video.\n"
        "Summarize the key discussion points, common questions, and any answers given.\n"
        "Keep your summary under 150 words. Be concise and helpful.\n\n"
        f"Comments:\n{text_blob}"
    )

    from app.utils import ai_text
    summary = ai_text.short_completion(prompt, max_tokens=500) or "AI summary is unavailable right now. Please try again shortly."

    return AISummaryResponse(summary=summary, comment_count=len(comments))
