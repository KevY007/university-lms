from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


# ── Submit ────────────────────────────────────────────────────────────────────

class ReviewCreate(BaseModel):
    course_id:            int
    rating_overall:       float = Field(..., ge=1.0, le=5.0)
    rating_clarity:       float = Field(..., ge=1.0, le=5.0)
    rating_knowledge:     float = Field(..., ge=1.0, le=5.0)
    rating_engagement:    float = Field(..., ge=1.0, le=5.0)
    rating_support:       float = Field(..., ge=1.0, le=5.0)
    rating_communication: float = Field(..., ge=1.0, le=5.0)
    rating_practical:     float = Field(..., ge=1.0, le=5.0)
    review_text:          Optional[str] = None

    @field_validator("review_text")
    @classmethod
    def validate_text(cls, v: Optional[str]) -> Optional[str]:
        if v and len(v.strip()) < 10:
            raise ValueError("Review text must be at least 10 characters")
        if v and len(v) > 2000:
            raise ValueError("Review text too long (max 2000 chars)")
        return v.strip() if v else None


# ── Eligibility ───────────────────────────────────────────────────────────────

class ReviewEligibility(BaseModel):
    can_review:       bool
    reason:           str
    session_count:    int
    already_reviewed: bool
    min_sessions:     int


# ── Teacher-facing (anonymized) ───────────────────────────────────────────────

class ReviewAnonymized(BaseModel):
    id:                   int
    course_id:            int
    semester:             str
    year:                 int
    rating_overall:       float
    rating_clarity:       float
    rating_knowledge:     float
    rating_engagement:    float
    rating_support:       float
    rating_communication: float
    rating_practical:     float
    review_text:          Optional[str]
    sentiment_score:      Optional[float]
    moderation_status:    str
    created_at:           datetime

    class Config:
        from_attributes = True


class CourseRatingSummary(BaseModel):
    course_id:            int
    course_name:          str
    semester:             str
    year:                 int
    avg_overall:          float
    avg_clarity:          float
    avg_knowledge:        float
    avg_engagement:       float
    avg_support:          float
    avg_communication:    float
    avg_practical:        float
    review_count:         int
    sentiment_avg:        Optional[float]
    strengths:            List[str]
    weaknesses:           List[str]
    reviews:              List[ReviewAnonymized] = []


class TeacherProfile(BaseModel):
    teacher_id:       int
    teacher_name:     str
    overall_rating:   float
    total_reviews:    int
    course_summaries: List[CourseRatingSummary]
    ai_summary:       Optional[str] = None


# ── Dispute ───────────────────────────────────────────────────────────────────

class DisputeCreate(BaseModel):
    review_id:    int
    reason:       str = Field(..., min_length=20, max_length=2000)
    defense_text: Optional[str] = Field(None, max_length=3000)


class DisputeResponse(BaseModel):
    id:           int
    review_id:    int
    teacher_id:   int
    reason:       str
    defense_text: Optional[str]
    status:       str
    admin_notes:  Optional[str]
    resolved_at:  Optional[datetime]
    created_at:   datetime

    class Config:
        from_attributes = True


# ── Admin-facing (full data) ──────────────────────────────────────────────────

class ReviewAdminView(BaseModel):
    id:                   int
    teacher_id:           int
    teacher_name:         str
    teacher_email:        str
    course_id:            int
    course_name:          str
    reviewer_id:          Optional[int]
    reviewer_email:       Optional[str]
    semester:             str
    year:                 int
    rating_overall:       float
    rating_clarity:       float
    rating_knowledge:     float
    rating_engagement:    float
    rating_support:       float
    rating_communication: float
    rating_practical:     float
    review_text:          Optional[str]
    sentiment_score:      Optional[float]
    ai_anomaly_score:     Optional[float]
    is_spam:              bool
    is_verified_student:  bool
    moderation_status:    str
    admin_notes:          Optional[str]
    sessions_at_review:   int
    dispute_count:        int
    created_at:           datetime

    class Config:
        from_attributes = True


class DisputeAdminView(BaseModel):
    id:              int
    review_id:       int
    teacher_id:      int
    teacher_name:    str
    teacher_email:   str
    course_name:     str
    reason:          str
    defense_text:    Optional[str]
    status:          str
    admin_notes:     Optional[str]
    resolved_at:     Optional[datetime]
    created_at:      datetime

    class Config:
        from_attributes = True


class ModerateReviewRequest(BaseModel):
    action: str          # approve | reject | flag | unflag
    notes:  Optional[str] = None


class ResolveDisputeRequest(BaseModel):
    action:      str     # kept | removed
    admin_notes: Optional[str] = None


class TeacherMatrixRow(BaseModel):
    teacher_id:      int
    teacher_name:    str
    teacher_email:   str
    overall_rating:  float
    total_reviews:   int
    dispute_count:   int
    course_count:    int
    courses:         List[CourseRatingSummary]


class TeacherMatrix(BaseModel):
    teachers: List[TeacherMatrixRow]
    generated_at: datetime
