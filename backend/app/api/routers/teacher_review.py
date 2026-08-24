"""
Course-wise + subject-wise teacher evaluation system.

Routes (no prefix — included in main_router without prefix):

  Student:
    GET   /reviews/eligibility/{course_id}/   check if student can review
    POST  /reviews/                           submit review

  Teacher (faculty):
    GET   /reviews/my-profile/               full profile across all courses
    GET   /reviews/my-courses/{course_id}/   reviews for one course (anonymized)
    POST  /reviews/disputes/                 file a dispute
    GET   /reviews/disputes/my/             own disputes

  Admin:
    GET   /reviews/admin/all/                all reviews with filters
    GET   /reviews/admin/disputes/           disputes queue
    PATCH /reviews/admin/{review_id}/moderate/          moderate review
    PATCH /reviews/admin/disputes/{dispute_id}/resolve/ resolve dispute
    GET   /reviews/admin/matrix/             teacher performance matrix
    POST  /reviews/admin/ai-scan/            AI analysis on pending reviews
"""
import os
import statistics
from datetime import datetime, timezone
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.core.dependencies import get_db
from app.models.audit_log import AuditLog
from app.models.course import Course
from app.models.registered_course import RegisteredCourse
from app.models.semester_config import SemesterConfig
from app.models.teacher_review import ReviewDispute, TeacherReview
from app.models.user import User
from app.schemas.teacher_review import (
    CourseRatingSummary,
    DisputeAdminView,
    DisputeCreate,
    DisputeResponse,
    ModerateReviewRequest,
    ResolveDisputeRequest,
    ReviewAdminView,
    ReviewAnonymized,
    ReviewCreate,
    ReviewEligibility,
    TeacherMatrix,
    TeacherMatrixRow,
    TeacherProfile,
)
from app.utils.constant.globals import UserRole

router = APIRouter()

MIN_SESSIONS = 3  # minimum session pings before a student may review


# ── Helpers ────────────────────────────────────────────────────────────────────

def _current_semester(db: Session):
    cfg = db.query(SemesterConfig).first()
    if cfg:
        return cfg.current_semester, cfg.current_year
    now = datetime.now()
    sem = "Fall" if now.month >= 9 or now.month == 1 else ("Spring" if now.month <= 5 else "Summer")
    return sem, now.year


def _session_count(db: Session, user_id: int, course_id: int) -> int:
    return (
        db.query(AuditLog)
        .filter(
            AuditLog.user_id == user_id,
            AuditLog.course_id == course_id,
            AuditLog.action == "SESSION",
        )
        .count()
    )


def _avg(values: list) -> float:
    vals = [v for v in values if v is not None]
    return round(statistics.mean(vals), 2) if vals else 0.0


def _strengths_weaknesses(summary: dict) -> tuple[list, list]:
    dims = {
        "clarity":       summary["avg_clarity"],
        "knowledge":     summary["avg_knowledge"],
        "engagement":    summary["avg_engagement"],
        "support":       summary["avg_support"],
        "communication": summary["avg_communication"],
        "practical":     summary["avg_practical"],
    }
    label = {
        "clarity":       "Teaching clarity",
        "knowledge":     "Subject knowledge",
        "engagement":    "Student engagement",
        "support":       "Assignment support",
        "communication": "Communication",
        "practical":     "Practical explanation",
    }
    sorted_dims = sorted(dims.items(), key=lambda x: x[1], reverse=True)
    strengths  = [label[k] for k, v in sorted_dims if v >= 3.8][:3]
    weaknesses = [label[k] for k, v in sorted_dims if v < 3.5][:3]
    return strengths, weaknesses


def _build_course_summary(db: Session, teacher_id: int, course_id: int, semester: str = None, year: int = None) -> Optional[CourseRatingSummary]:
    course = db.query(Course).filter_by(id=course_id).first()
    if not course:
        return None

    q = db.query(TeacherReview).filter(
        TeacherReview.teacher_id == teacher_id,
        TeacherReview.course_id == course_id,
        TeacherReview.moderation_status != "rejected",
        TeacherReview.is_spam == False,
    )
    if semester:
        q = q.filter(TeacherReview.semester == semester, TeacherReview.year == year)

    reviews = q.order_by(TeacherReview.created_at.desc()).all()
    if not reviews:
        return None

    s = {
        "avg_overall":       _avg([r.rating_overall       for r in reviews]),
        "avg_clarity":       _avg([r.rating_clarity       for r in reviews]),
        "avg_knowledge":     _avg([r.rating_knowledge     for r in reviews]),
        "avg_engagement":    _avg([r.rating_engagement    for r in reviews]),
        "avg_support":       _avg([r.rating_support       for r in reviews]),
        "avg_communication": _avg([r.rating_communication for r in reviews]),
        "avg_practical":     _avg([r.rating_practical     for r in reviews]),
    }
    strengths, weaknesses = _strengths_weaknesses(s)
    sem_label = reviews[0].semester if reviews else (semester or "")
    yr_label  = reviews[0].year     if reviews else (year or 0)

    anon_reviews = [
        ReviewAnonymized(
            id=r.id,
            course_id=r.course_id,
            semester=r.semester,
            year=r.year,
            rating_overall=r.rating_overall,
            rating_clarity=r.rating_clarity,
            rating_knowledge=r.rating_knowledge,
            rating_engagement=r.rating_engagement,
            rating_support=r.rating_support,
            rating_communication=r.rating_communication,
            rating_practical=r.rating_practical,
            review_text=r.review_text,
            sentiment_score=r.sentiment_score,
            moderation_status=r.moderation_status,
            created_at=r.created_at,
        )
        for r in reviews
    ]

    return CourseRatingSummary(
        course_id=course_id,
        course_name=course.name,
        semester=sem_label,
        year=yr_label,
        **s,
        review_count=len(reviews),
        sentiment_avg=_avg([r.sentiment_score for r in reviews if r.sentiment_score is not None]) or None,
        strengths=strengths,
        weaknesses=weaknesses,
        reviews=anon_reviews,
    )


def _ai_anomaly_score(body: ReviewCreate) -> float:
    score = 0.0
    ratings = [
        body.rating_overall, body.rating_clarity, body.rating_knowledge,
        body.rating_engagement, body.rating_support, body.rating_communication, body.rating_practical,
    ]
    # All ratings identical → suspicious
    if len(set(ratings)) == 1:
        score += 0.4
    # All extreme (all 1 or all 5)
    if all(r in (1.0, 5.0) for r in ratings):
        score += 0.3
    # No text
    if not body.review_text:
        score += 0.15
    elif len(body.review_text.strip()) < 20:
        score += 0.1
    # Variance very low
    try:
        if statistics.stdev(ratings) < 0.1:
            score += 0.2
    except Exception:
        pass
    return min(round(score, 2), 1.0)


async def _run_sentiment(text: str) -> float:
    """Call Groq to score sentiment of review text. Returns -1.0 to 1.0."""
    if not text or len(text.strip()) < 5:
        return 0.0
    try:
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"])
        prompt = (
            "Rate the sentiment of this student course review on a scale from -1.0 (very negative) "
            "to 1.0 (very positive). Respond with ONLY a decimal number, nothing else.\n\n"
            f"Review: {text[:500]}"
        )
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            # 256 not 10: gpt-oss reasons before emitting, and a tiny budget
            # returns empty content, which float() then rejects.
            max_tokens=256,
        )
        raw = resp.choices[0].message.content.strip()
        val = float(raw)
        return max(-1.0, min(1.0, val))
    except Exception:
        return 0.0


async def _run_ai_course_summary(reviews: list) -> str:
    """Generate a text summary of a course's reviews using Groq."""
    if not reviews:
        return ""
    lines = [r.review_text for r in reviews if r.review_text][:30]
    if not lines:
        return "No written feedback available."
    blob = "\n".join(f"- {t}" for t in lines)
    try:
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"])
        prompt = (
            "You are an academic quality analyst. Below are anonymous student reviews of a university course/teacher.\n"
            "Summarize the key themes in 2-3 concise sentences. Focus on strengths and areas of improvement.\n"
            "Do NOT mention any identifying info.\n\n"
            f"Reviews:\n{blob}"
        )
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=200,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return ""


# ── Student endpoints ─────────────────────────────────────────────────────────

@router.get("/reviews/eligibility/{course_id}/", response_model=ReviewEligibility)
async def check_eligibility(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Check if current student is eligible to review a course."""
    # Enrollment check
    enrolled = db.query(RegisteredCourse).filter_by(
        user_id=current_user.id, course_id=course_id
    ).first()
    if not enrolled:
        return ReviewEligibility(can_review=False, reason="Not enrolled in this course",
                                  session_count=0, already_reviewed=False, min_sessions=MIN_SESSIONS)

    sem, yr = _current_semester(db)
    session_count = _session_count(db, current_user.id, course_id)

    already = db.query(TeacherReview).filter_by(
        reviewer_id=current_user.id, course_id=course_id, semester=sem, year=yr
    ).first()

    if already:
        return ReviewEligibility(can_review=False, reason="Already reviewed this course this semester",
                                  session_count=session_count, already_reviewed=True, min_sessions=MIN_SESSIONS)

    if session_count < MIN_SESSIONS:
        return ReviewEligibility(
            can_review=False,
            reason=f"Need at least {MIN_SESSIONS} active sessions before reviewing (you have {session_count})",
            session_count=session_count,
            already_reviewed=False,
            min_sessions=MIN_SESSIONS,
        )

    return ReviewEligibility(can_review=True, reason="Eligible to review",
                              session_count=session_count, already_reviewed=False, min_sessions=MIN_SESSIONS)


@router.post("/reviews/", response_model=ReviewAnonymized)
async def submit_review(
    body: ReviewCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Student submits a course/teacher review."""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(403, "Only students can submit reviews")

    course = db.query(Course).filter_by(id=body.course_id).first()
    if not course:
        raise HTTPException(404, "Course not found")

    enrolled = db.query(RegisteredCourse).filter_by(
        user_id=current_user.id, course_id=body.course_id
    ).first()
    if not enrolled:
        raise HTTPException(403, "Not enrolled in this course")

    sem, yr = _current_semester(db)
    session_count = _session_count(db, current_user.id, body.course_id)

    existing = db.query(TeacherReview).filter_by(
        reviewer_id=current_user.id, course_id=body.course_id, semester=sem, year=yr
    ).first()
    if existing:
        raise HTTPException(409, "Already reviewed this course this semester")

    if session_count < MIN_SESSIONS:
        raise HTTPException(403, f"Need at least {MIN_SESSIONS} active sessions (you have {session_count})")

    anomaly = _ai_anomaly_score(body)
    sentiment = await _run_sentiment(body.review_text or "")

    review = TeacherReview(
        teacher_id=course.instructor_id,
        course_id=body.course_id,
        reviewer_id=current_user.id,
        semester=sem,
        year=yr,
        rating_overall=body.rating_overall,
        rating_clarity=body.rating_clarity,
        rating_knowledge=body.rating_knowledge,
        rating_engagement=body.rating_engagement,
        rating_support=body.rating_support,
        rating_communication=body.rating_communication,
        rating_practical=body.rating_practical,
        review_text=body.review_text,
        sentiment_score=sentiment,
        ai_anomaly_score=anomaly,
        is_spam=anomaly >= 0.7,
        is_verified_student=True,
        moderation_status="flagged" if anomaly >= 0.7 else "approved",
        sessions_at_review=session_count,
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    return ReviewAnonymized(
        id=review.id,
        course_id=review.course_id,
        semester=review.semester,
        year=review.year,
        rating_overall=review.rating_overall,
        rating_clarity=review.rating_clarity,
        rating_knowledge=review.rating_knowledge,
        rating_engagement=review.rating_engagement,
        rating_support=review.rating_support,
        rating_communication=review.rating_communication,
        rating_practical=review.rating_practical,
        review_text=review.review_text,
        sentiment_score=review.sentiment_score,
        moderation_status=review.moderation_status,
        created_at=review.created_at,
    )


# ── Teacher endpoints (faculty) ───────────────────────────────────────────────

@router.get("/reviews/my-profile/", response_model=TeacherProfile)
async def get_my_profile(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Faculty: full anonymized performance profile across all courses."""
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(403, "Faculty only")

    teacher_id = current_user.id
    course_ids = [
        r[0] for r in db.query(TeacherReview.course_id)
        .filter(TeacherReview.teacher_id == teacher_id)
        .distinct()
        .all()
    ]

    summaries = []
    all_ratings = []
    all_reviews_for_ai = []

    for cid in course_ids:
        s = _build_course_summary(db, teacher_id, cid)
        if s:
            summaries.append(s)
            all_ratings.extend([r.rating_overall for r in s.reviews])
            all_reviews_for_ai.extend(
                [type("R", (), {"review_text": r.review_text})() for r in s.reviews if r.review_text]
            )

    overall = round(_avg(all_ratings), 2) if all_ratings else 0.0
    ai_summary = await _run_ai_course_summary(all_reviews_for_ai) if all_reviews_for_ai else None

    name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip() or current_user.email

    return TeacherProfile(
        teacher_id=teacher_id,
        teacher_name=name,
        overall_rating=overall,
        total_reviews=len(all_ratings),
        course_summaries=summaries,
        ai_summary=ai_summary,
    )


@router.get("/reviews/my-courses/{course_id}/", response_model=Optional[CourseRatingSummary])
async def get_my_course_reviews(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Faculty: anonymized reviews for one specific course."""
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(403, "Faculty only")

    course = db.query(Course).filter_by(id=course_id).first()
    if not course:
        raise HTTPException(404, "Course not found")
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(403, "Not your course")

    summary = _build_course_summary(db, course.instructor_id, course_id)
    return summary  # None → 200 with null body when no reviews yet


@router.post("/reviews/disputes/", response_model=DisputeResponse)
async def file_dispute(
    body: DisputeCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Faculty: file a dispute for a suspicious or unfair review."""
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(403, "Faculty only")

    review = db.query(TeacherReview).filter_by(id=body.review_id).first()
    if not review:
        raise HTTPException(404, "Review not found")
    if review.teacher_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "This is not a review of your courses")

    existing = db.query(ReviewDispute).filter_by(
        review_id=body.review_id, teacher_id=current_user.id
    ).first()
    if existing:
        raise HTTPException(409, "Dispute already filed for this review")

    dispute = ReviewDispute(
        review_id=body.review_id,
        teacher_id=current_user.id,
        reason=body.reason,
        defense_text=body.defense_text,
    )
    db.add(dispute)
    db.commit()
    db.refresh(dispute)
    return dispute


@router.get("/reviews/disputes/my/", response_model=List[DisputeResponse])
async def get_my_disputes(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Faculty: view own dispute submissions."""
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(403, "Faculty only")
    return (
        db.query(ReviewDispute)
        .filter(ReviewDispute.teacher_id == current_user.id)
        .order_by(ReviewDispute.created_at.desc())
        .all()
    )


# ── Admin endpoints ───────────────────────────────────────────────────────────

def _admin_review_view(r: TeacherReview, db: Session) -> ReviewAdminView:
    teacher = db.query(User).filter_by(id=r.teacher_id).first()
    course  = db.query(Course).filter_by(id=r.course_id).first()
    reviewer = db.query(User).filter_by(id=r.reviewer_id).first() if r.reviewer_id else None
    disputes = db.query(ReviewDispute).filter_by(review_id=r.id).count()
    return ReviewAdminView(
        id=r.id,
        teacher_id=r.teacher_id,
        teacher_name=f"{(teacher.first_name or '')} {(teacher.last_name or '')}".strip() if teacher else "Unknown",
        teacher_email=teacher.email if teacher else "",
        course_id=r.course_id,
        course_name=course.name if course else "Unknown",
        reviewer_id=r.reviewer_id,
        reviewer_email=reviewer.email if reviewer else None,
        semester=r.semester,
        year=r.year,
        rating_overall=r.rating_overall,
        rating_clarity=r.rating_clarity,
        rating_knowledge=r.rating_knowledge,
        rating_engagement=r.rating_engagement,
        rating_support=r.rating_support,
        rating_communication=r.rating_communication,
        rating_practical=r.rating_practical,
        review_text=r.review_text,
        sentiment_score=r.sentiment_score,
        ai_anomaly_score=r.ai_anomaly_score,
        is_spam=r.is_spam,
        is_verified_student=r.is_verified_student,
        moderation_status=r.moderation_status,
        admin_notes=r.admin_notes,
        sessions_at_review=r.sessions_at_review,
        dispute_count=disputes,
        created_at=r.created_at,
    )


@router.get("/reviews/admin/all/", response_model=List[ReviewAdminView])
async def admin_list_reviews(
    teacher_id:        Optional[int]  = Query(None),
    course_id:         Optional[int]  = Query(None),
    moderation_status: Optional[str]  = Query(None),
    is_spam:           Optional[bool] = Query(None),
    page:              int            = Query(1, ge=1),
    size:              int            = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    q = db.query(TeacherReview)
    if teacher_id:        q = q.filter(TeacherReview.teacher_id == teacher_id)
    if course_id:         q = q.filter(TeacherReview.course_id  == course_id)
    if moderation_status: q = q.filter(TeacherReview.moderation_status == moderation_status)
    if is_spam is not None: q = q.filter(TeacherReview.is_spam == is_spam)

    reviews = q.order_by(TeacherReview.created_at.desc()).offset((page - 1) * size).limit(size).all()
    return [_admin_review_view(r, db) for r in reviews]


@router.patch("/reviews/admin/{review_id}/moderate/")
async def moderate_review(
    review_id: int,
    body: ModerateReviewRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    review = db.query(TeacherReview).filter_by(id=review_id).first()
    if not review:
        raise HTTPException(404, "Review not found")

    action = body.action.lower()
    if action not in ("approve", "reject", "flag", "unflag"):
        raise HTTPException(422, "action must be approve|reject|flag|unflag")

    review.moderation_status = {"approve": "approved", "reject": "rejected",
                                 "flag": "flagged", "unflag": "approved"}[action]
    if action == "flag":
        review.is_spam = True
    if action == "unflag":
        review.is_spam = False
    if body.notes:
        review.admin_notes = body.notes
    db.commit()
    return {"detail": f"Review {action}d", "moderation_status": review.moderation_status}


@router.get("/reviews/admin/disputes/", response_model=List[DisputeAdminView])
async def admin_list_disputes(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    q = db.query(ReviewDispute)
    if status:
        q = q.filter(ReviewDispute.status == status)

    disputes = q.order_by(ReviewDispute.created_at.desc()).all()
    result = []
    for d in disputes:
        teacher = db.query(User).filter_by(id=d.teacher_id).first()
        review  = db.query(TeacherReview).filter_by(id=d.review_id).first()
        course  = db.query(Course).filter_by(id=review.course_id).first() if review else None
        result.append(DisputeAdminView(
            id=d.id,
            review_id=d.review_id,
            teacher_id=d.teacher_id,
            teacher_name=f"{(teacher.first_name or '')} {(teacher.last_name or '')}".strip() if teacher else "Unknown",
            teacher_email=teacher.email if teacher else "",
            course_name=course.name if course else "Unknown",
            reason=d.reason,
            defense_text=d.defense_text,
            status=d.status,
            admin_notes=d.admin_notes,
            resolved_at=d.resolved_at,
            created_at=d.created_at,
        ))
    return result


@router.patch("/reviews/admin/disputes/{dispute_id}/resolve/")
async def resolve_dispute(
    dispute_id: int,
    body: ResolveDisputeRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    dispute = db.query(ReviewDispute).filter_by(id=dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    action = body.action.lower()
    if action not in ("kept", "removed"):
        raise HTTPException(422, "action must be kept|removed")

    if action == "removed":
        review = db.query(TeacherReview).filter_by(id=dispute.review_id).first()
        if review:
            review.moderation_status = "rejected"
            review.is_spam = True
        dispute.status = "resolved_removed"
    else:
        dispute.status = "resolved_kept"

    dispute.admin_notes  = body.admin_notes
    dispute.resolved_by_id = current_user.id
    dispute.resolved_at  = datetime.now(timezone.utc)
    db.commit()
    return {"detail": f"Dispute resolved: review {action}", "status": dispute.status}


@router.get("/reviews/admin/matrix/", response_model=TeacherMatrix)
async def get_teacher_matrix(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Admin: full teacher performance matrix across all courses."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    teacher_ids = [
        r[0] for r in db.query(TeacherReview.teacher_id).distinct().all()
    ]

    rows = []
    for tid in teacher_ids:
        teacher = db.query(User).filter_by(id=tid).first()
        if not teacher:
            continue

        course_ids = [
            r[0] for r in db.query(TeacherReview.course_id)
            .filter(TeacherReview.teacher_id == tid).distinct().all()
        ]

        summaries = []
        all_ratings = []
        for cid in course_ids:
            s = _build_course_summary(db, tid, cid)
            if s:
                summaries.append(s)
                all_ratings.extend([r.rating_overall for r in s.reviews])

        dispute_count = db.query(ReviewDispute).filter_by(teacher_id=tid).count()

        rows.append(TeacherMatrixRow(
            teacher_id=tid,
            teacher_name=f"{(teacher.first_name or '')} {(teacher.last_name or '')}".strip() or teacher.email,
            teacher_email=teacher.email,
            overall_rating=round(_avg(all_ratings), 2),
            total_reviews=len(all_ratings),
            dispute_count=dispute_count,
            course_count=len(summaries),
            courses=summaries,
        ))

    rows.sort(key=lambda r: r.overall_rating, reverse=True)
    return TeacherMatrix(teachers=rows, generated_at=datetime.now(timezone.utc))


@router.post("/reviews/admin/ai-scan/")
async def ai_scan_pending(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Admin: run AI sentiment + anomaly scan on all pending/approved reviews without scores."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Admin only")

    reviews = (
        db.query(TeacherReview)
        .filter(TeacherReview.sentiment_score == None)
        .limit(50)
        .all()
    )
    updated = 0
    for r in reviews:
        if r.review_text:
            r.sentiment_score = await _run_sentiment(r.review_text)
        updated += 1

    db.commit()
    return {"detail": f"Scanned {updated} reviews", "updated": updated}
