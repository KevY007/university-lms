"""
Lecture-level feedback system.

Feedback is entirely OPTIONAL. Students are never required or blocked.

Routes:

  Student:
    GET  /lecture-feedback/status/{upload_id}/   has student already submitted?
    POST /lecture-feedback/                      submit feedback (optional)

  Teacher (faculty):
    GET  /lecture-feedback/my-course/{course_id}/   per-lecture summaries for instructor's course

  Admin:
    GET  /lecture-feedback/admin/course/{course_id}/  same but for any course
    POST /lecture-feedback/admin/ai-scan/             batch sentiment + AI summary
"""
import os
import statistics
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from groq import Groq
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core.dependencies import get_db
from app.models.course import Course
from app.models.course_upload import CourseUpload
from app.models.lecture_feedback import LectureFeedback
from app.models.registered_course import RegisteredCourse
from app.models.user import User
from app.schemas.lecture_feedback import (
    CourseFeedbackSummary,
    FeedbackCreate,
    FeedbackOut,
    FeedbackStatus,
    LectureFeedbackSummary,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


# ── Confidence scoring ────────────────────────────────────────────────────────

def _confidence(count: int) -> tuple[str, float]:
    """Return (label, 0-1 score) from response count."""
    if count == 0:  return "none",     0.0
    if count <= 5:  return "very_low", 0.1 + count * 0.02
    if count <= 15: return "low",      0.2 + (count - 5) * 0.02
    if count <= 30: return "medium",   0.4 + (count - 15) * 0.02
    if count <= 50: return "high",     0.7 + (count - 30) * 0.01
    return "very_high", min(1.0, 0.9 + (count - 50) * 0.002)


def _avg(vals: list) -> float:
    return round(statistics.mean(vals), 2) if vals else 0.0


# ── AI helpers ────────────────────────────────────────────────────────────────

def _run_sentiment(text: str) -> Optional[float]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{
                "role": "user",
                "content": (
                    f"Rate the sentiment of this lecture feedback from -1.0 (very negative) "
                    f"to 1.0 (very positive). Reply with only a decimal number.\n\nText: {text}"
                ),
            }],
            # 256 not 10: gpt-oss reasons before emitting, and a tiny budget
            # returns empty content, which float() then rejects.
            max_tokens=256,
        )
        return float(resp.choices[0].message.content.strip())
    except Exception:
        return None


def _run_ai_summary(texts: list[str], confidence_label: str) -> Optional[str]:
    if not texts:
        return None
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        combined = "\n- ".join(texts[:30])
        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{
                "role": "user",
                "content": (
                    f"You are analysing anonymous student feedback for a university lecture. "
                    f"The following feedback was submitted (note: confidence is {confidence_label} based on response volume). "
                    f"Write a 2-sentence anonymized summary for the instructor focusing on what worked well "
                    f"and what to improve. Do not reveal individual student identities.\n\n"
                    f"Feedback:\n- {combined}"
                ),
            }],
            max_tokens=150,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return None


# ── Aggregation helper ────────────────────────────────────────────────────────

def _build_lecture_summary(
    db: Session, upload: CourseUpload
) -> LectureFeedbackSummary:
    feedbacks: list[LectureFeedback] = (
        db.query(LectureFeedback)
        .filter(LectureFeedback.upload_id == upload.id)
        .all()
    )

    count = len(feedbacks)
    label, score = _confidence(count)

    if count == 0:
        return LectureFeedbackSummary(
            upload_id=upload.id,
            upload_name=upload.name,
            response_count=0,
            confidence_label="none",
            confidence_score=0.0,
            avg_overall=0.0,
            avg_clarity=0.0,
            avg_pace=0.0,
            avg_usefulness=0.0,
            difficulty_dist={"too_easy": 0, "just_right": 0, "too_hard": 0},
            sentiment_avg=None,
            ai_summary=None,
            positive_themes=[],
            improvement_areas=[],
        )

    avg_overall    = _avg([f.rating_overall    for f in feedbacks])
    avg_clarity    = _avg([f.rating_clarity    for f in feedbacks])
    avg_pace       = _avg([f.rating_pace       for f in feedbacks])
    avg_usefulness = _avg([f.rating_usefulness for f in feedbacks])

    diff_dist = {"too_easy": 0, "just_right": 0, "too_hard": 0}
    for f in feedbacks:
        if f.difficulty_level in diff_dist:
            diff_dist[f.difficulty_level] += 1

    sentiments = [f.sentiment_score for f in feedbacks if f.sentiment_score is not None]
    sentiment_avg = round(statistics.mean(sentiments), 3) if sentiments else None

    # Positive themes: dims >= 4.0
    avgs = {"Clarity": avg_clarity, "Pace": avg_pace, "Usefulness": avg_usefulness, "Overall": avg_overall}
    positive   = [k for k, v in avgs.items() if v >= 4.0]
    improvement = [k for k, v in avgs.items() if v < 3.5]

    texts = [f.feedback_text for f in feedbacks if f.feedback_text]
    ai_summary = _run_ai_summary(texts, label) if texts else None

    return LectureFeedbackSummary(
        upload_id=upload.id,
        upload_name=upload.name,
        response_count=count,
        confidence_label=label,
        confidence_score=round(score, 2),
        avg_overall=avg_overall,
        avg_clarity=avg_clarity,
        avg_pace=avg_pace,
        avg_usefulness=avg_usefulness,
        difficulty_dist=diff_dist,
        sentiment_avg=sentiment_avg,
        ai_summary=ai_summary,
        positive_themes=positive,
        improvement_areas=improvement,
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/lecture-feedback/status/{upload_id}/", response_model=FeedbackStatus)
def check_feedback_status(
    upload_id: int,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    """Check if current student already submitted feedback for this lecture."""
    existing = (
        db.query(LectureFeedback)
        .filter(
            LectureFeedback.upload_id == upload_id,
            LectureFeedback.student_id == current_user.id,
        )
        .first()
    )
    return FeedbackStatus(already_submitted=existing is not None, upload_id=upload_id)


@router.post("/lecture-feedback/", response_model=FeedbackOut)
def submit_feedback(
    body: FeedbackCreate,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    """
    Optionally submit feedback for a lecture.
    Student must be enrolled; duplicate submissions are rejected.
    """
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can submit lecture feedback")

    upload = db.query(CourseUpload).filter(CourseUpload.id == body.upload_id).first()
    if not upload:
        raise HTTPException(status_code=404, detail="Lecture not found")

    # Enrollment check
    enrolled = (
        db.query(RegisteredCourse)
        .filter(
            RegisteredCourse.course_id == upload.course_id,
            RegisteredCourse.user_id == current_user.id,
        )
        .first()
    )
    if not enrolled:
        raise HTTPException(status_code=403, detail="Not enrolled in this course")

    # Duplicate check
    existing = (
        db.query(LectureFeedback)
        .filter(
            LectureFeedback.upload_id == body.upload_id,
            LectureFeedback.student_id == current_user.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Already submitted feedback for this lecture")

    sentiment = _run_sentiment(body.feedback_text) if body.feedback_text else None

    fb = LectureFeedback(
        upload_id=body.upload_id,
        student_id=current_user.id,
        course_id=upload.course_id,
        rating_overall=body.rating_overall,
        rating_clarity=body.rating_clarity,
        rating_pace=body.rating_pace,
        rating_usefulness=body.rating_usefulness,
        difficulty_level=body.difficulty_level,
        feedback_text=body.feedback_text,
        sentiment_score=sentiment,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


@router.get("/lecture-feedback/my-course/{course_id}/", response_model=CourseFeedbackSummary)
def get_my_course_feedback(
    course_id: int,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    """Faculty: get aggregated, anonymized feedback for all lectures in their course."""
    if current_user.role not in (UserRole.FACULTY, UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Faculty/Admin only")

    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    uploads = (
        db.query(CourseUpload)
        .filter(CourseUpload.course_id == course_id)
        .order_by(CourseUpload.created_at)
        .all()
    )

    summaries = [_build_lecture_summary(db, u) for u in uploads]
    total = sum(s.response_count for s in summaries)

    return CourseFeedbackSummary(
        course_id=course_id,
        course_name=course.name,
        lectures=summaries,
        total_responses=total,
    )


@router.get("/lecture-feedback/admin/course/{course_id}/", response_model=CourseFeedbackSummary)
def admin_get_course_feedback(
    course_id: int,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    """Admin: same as faculty view but for any course."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")

    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    uploads = (
        db.query(CourseUpload)
        .filter(CourseUpload.course_id == course_id)
        .order_by(CourseUpload.created_at)
        .all()
    )

    summaries = [_build_lecture_summary(db, u) for u in uploads]
    total = sum(s.response_count for s in summaries)

    return CourseFeedbackSummary(
        course_id=course_id,
        course_name=course.name,
        lectures=summaries,
        total_responses=total,
    )


@router.post("/lecture-feedback/admin/ai-scan/")
def admin_ai_scan(
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    """Admin: run sentiment analysis on all unscored feedback entries."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")

    pending = (
        db.query(LectureFeedback)
        .filter(
            LectureFeedback.sentiment_score.is_(None),
            LectureFeedback.feedback_text.isnot(None),
        )
        .all()
    )

    updated = 0
    for fb in pending:
        score = _run_sentiment(fb.feedback_text)
        if score is not None:
            fb.sentiment_score = score
            updated += 1

    db.commit()
    return {"detail": f"Scanned {len(pending)} feedback entries", "updated": updated}
