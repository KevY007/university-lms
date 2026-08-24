"""
Weekly class feedback system.

Feedback is OPTIONAL — students are never forced or blocked.
One submission per student per course per week (keyed by Monday date).
Teachers see only aggregated, anonymized data with confidence scores.

Routes:
  Student:
    GET  /weekly-feedback/status/{course_id}/{week_start}/
    POST /weekly-feedback/

  Faculty (own courses only):
    GET  /weekly-feedback/course/{course_id}/

  Admin (any course):
    GET  /weekly-feedback/admin/course/{course_id}/
    POST /weekly-feedback/admin/ai-scan/
"""
import os
import statistics
from datetime import date, timedelta
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from groq import Groq
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core.dependencies import get_db
from app.models.course import Course
from app.models.registered_course import RegisteredCourse
from app.models.user import User
from app.models.weekly_feedback import WeeklyCourseFeedback
from app.schemas.weekly_feedback import (
    CourseWeeklyFeedbackView,
    WeeklyFeedbackCreate,
    WeeklyFeedbackStatus,
    WeekSummary,
)
from app.utils.constant.globals import UserRole

router = APIRouter()


# ── helpers ───────────────────────────────────────────────────────────────────

def _monday(d: date) -> date:
    """Return Monday of the week containing d."""
    return d - timedelta(days=d.weekday())


def _week_label(monday: date) -> str:
    sunday = monday + timedelta(days=6)
    return f"{monday.strftime('%b %d')} – {sunday.strftime('%b %d, %Y')}"


def _confidence(count: int) -> tuple[str, float]:
    if count == 0:   return "none",      0.0
    if count <= 3:   return "very_low",  0.1 + count * 0.03
    if count <= 10:  return "low",       0.2 + (count - 3) * 0.02
    if count <= 25:  return "medium",    0.35 + (count - 10) * 0.02
    if count <= 50:  return "high",      0.65 + (count - 25) * 0.01
    return "very_high", min(1.0, 0.9 + (count - 50) * 0.002)


def _avg(vals: list) -> float:
    return round(statistics.mean(vals), 2) if vals else 0.0


def _run_sentiment(text: str) -> Optional[float]:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    try:
        client = Groq(api_key=key)
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{
                "role": "user",
                "content": (
                    "Rate the sentiment of this weekly class feedback from -1.0 (very negative) "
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


def _run_ai_summary(texts: list[str], confidence_label: str, week_label: str) -> Optional[str]:
    if not texts:
        return None
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    try:
        combined = "\n- ".join(texts[:20])
        client = Groq(api_key=key)
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{
                "role": "user",
                "content": (
                    f"You are analysing anonymous student feedback for a university class session "
                    f"(week: {week_label}, data confidence: {confidence_label}). "
                    "Write a 2-sentence teaching-improvement summary for the instructor. "
                    "Highlight what worked well and one specific area to improve. "
                    "Do not reveal individual students. Keep it actionable and constructive.\n\n"
                    f"Feedback:\n- {combined}"
                ),
            }],
            max_tokens=160,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return None


def _build_week_summary(
    rows: list[WeeklyCourseFeedback], monday: date
) -> WeekSummary:
    count = len(rows)
    label, score = _confidence(count)
    wlabel = _week_label(monday)

    if count == 0:
        return WeekSummary(
            week_start=monday,
            week_label=wlabel,
            response_count=0,
            confidence_label="none",
            confidence_score=0.0,
            avg_overall=0.0,
            avg_clarity=0.0,
            avg_engagement=0.0,
            avg_pace=0.0,
            difficulty_dist={"too_easy": 0, "just_right": 0, "too_hard": 0},
            sentiment_avg=None,
            ai_summary=None,
            strengths=[],
            improvement_areas=[],
        )

    avg_overall    = _avg([r.rating_overall    for r in rows])
    avg_clarity    = _avg([r.rating_clarity    for r in rows])
    avg_engagement = _avg([r.rating_engagement for r in rows])
    avg_pace       = _avg([r.rating_pace       for r in rows])

    diff_dist = {"too_easy": 0, "just_right": 0, "too_hard": 0}
    for r in rows:
        if r.difficulty_level in diff_dist:
            diff_dist[r.difficulty_level] += 1

    sentiments = [r.sentiment_score for r in rows if r.sentiment_score is not None]
    sentiment_avg = round(statistics.mean(sentiments), 3) if sentiments else None

    avgs = {"Clarity": avg_clarity, "Engagement": avg_engagement, "Pace": avg_pace, "Overall": avg_overall}
    strengths         = [k for k, v in avgs.items() if v >= 4.0]
    improvement_areas = [k for k, v in avgs.items() if v < 3.5]

    texts = [r.feedback_text for r in rows if r.feedback_text]
    ai_summary = _run_ai_summary(texts, label, wlabel) if texts else None

    return WeekSummary(
        week_start=monday,
        week_label=wlabel,
        response_count=count,
        confidence_label=label,
        confidence_score=round(score, 2),
        avg_overall=avg_overall,
        avg_clarity=avg_clarity,
        avg_engagement=avg_engagement,
        avg_pace=avg_pace,
        difficulty_dist=diff_dist,
        sentiment_avg=sentiment_avg,
        ai_summary=ai_summary,
        strengths=strengths,
        improvement_areas=improvement_areas,
    )


def _build_course_view(
    db: Session, course: Course
) -> CourseWeeklyFeedbackView:
    all_rows: list[WeeklyCourseFeedback] = (
        db.query(WeeklyCourseFeedback)
        .filter(WeeklyCourseFeedback.course_id == course.id)
        .all()
    )

    # Group by week_start
    by_week: dict[date, list[WeeklyCourseFeedback]] = {}
    for r in all_rows:
        by_week.setdefault(r.week_start, []).append(r)

    summaries = [
        _build_week_summary(rows, monday)
        for monday, rows in sorted(by_week.items())
    ]

    total = sum(s.response_count for s in summaries)
    weeks_with_data = sum(1 for s in summaries if s.response_count > 0)
    all_overalls = [s.avg_overall for s in summaries if s.avg_overall > 0]
    overall_avg = _avg(all_overalls)

    return CourseWeeklyFeedbackView(
        course_id=course.id,
        course_name=course.name,
        total_responses=total,
        weeks_with_data=weeks_with_data,
        overall_avg=overall_avg,
        weeks=summaries,
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/weekly-feedback/status/{course_id}/{week_start}/", response_model=WeeklyFeedbackStatus)
def get_status(
    course_id: int,
    week_start: date,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    monday = _monday(week_start)
    existing = (
        db.query(WeeklyCourseFeedback)
        .filter(
            WeeklyCourseFeedback.course_id == course_id,
            WeeklyCourseFeedback.student_id == current_user.id,
            WeeklyCourseFeedback.week_start == monday,
        )
        .first()
    )
    return WeeklyFeedbackStatus(
        already_submitted=existing is not None,
        course_id=course_id,
        week_start=monday,
    )


@router.post("/weekly-feedback/", response_model=WeeklyFeedbackStatus)
def submit_feedback(
    body: WeeklyFeedbackCreate,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can submit weekly feedback")

    enrolled = (
        db.query(RegisteredCourse)
        .filter(
            RegisteredCourse.course_id == body.course_id,
            RegisteredCourse.user_id == current_user.id,
        )
        .first()
    )
    if not enrolled:
        raise HTTPException(status_code=403, detail="Not enrolled in this course")

    monday = _monday(body.week_start)

    existing = (
        db.query(WeeklyCourseFeedback)
        .filter(
            WeeklyCourseFeedback.course_id == body.course_id,
            WeeklyCourseFeedback.student_id == current_user.id,
            WeeklyCourseFeedback.week_start == monday,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Already submitted feedback for this week")

    sentiment = _run_sentiment(body.feedback_text) if body.feedback_text else None

    fb = WeeklyCourseFeedback(
        student_id=current_user.id,
        course_id=body.course_id,
        week_start=monday,
        rating_overall=body.rating_overall,
        rating_clarity=body.rating_clarity,
        rating_engagement=body.rating_engagement,
        rating_pace=body.rating_pace,
        difficulty_level=body.difficulty_level,
        feedback_text=body.feedback_text,
        sentiment_score=sentiment,
    )
    db.add(fb)
    db.commit()

    return WeeklyFeedbackStatus(already_submitted=True, course_id=body.course_id, week_start=monday)


@router.get("/weekly-feedback/course/{course_id}/", response_model=CourseWeeklyFeedbackView)
def faculty_course_view(
    course_id: int,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    if current_user.role not in (UserRole.FACULTY, UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Faculty/Admin only")

    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    return _build_course_view(db, course)


@router.get("/weekly-feedback/admin/course/{course_id}/", response_model=CourseWeeklyFeedbackView)
def admin_course_view(
    course_id: int,
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")

    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    return _build_course_view(db, course)


@router.post("/weekly-feedback/admin/ai-scan/")
def admin_ai_scan(
    current_user: Annotated[User, Depends(auth_functions.get_current_user)],
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")

    pending = (
        db.query(WeeklyCourseFeedback)
        .filter(
            WeeklyCourseFeedback.sentiment_score.is_(None),
            WeeklyCourseFeedback.feedback_text.isnot(None),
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
    return {"detail": f"Scanned {len(pending)} entries", "updated": updated}
