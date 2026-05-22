from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


DIFFICULTY_OPTIONS = {"too_easy", "just_right", "too_hard"}


class FeedbackCreate(BaseModel):
    upload_id:        int
    rating_overall:   float = Field(..., ge=1.0, le=5.0)
    rating_clarity:   float = Field(..., ge=1.0, le=5.0)
    rating_pace:      float = Field(..., ge=1.0, le=5.0)
    rating_usefulness:float = Field(..., ge=1.0, le=5.0)
    difficulty_level: Optional[str] = None
    feedback_text:    Optional[str] = None

    @field_validator("difficulty_level")
    @classmethod
    def validate_difficulty(cls, v: Optional[str]) -> Optional[str]:
        if v and v not in DIFFICULTY_OPTIONS:
            raise ValueError(f"difficulty_level must be one of {DIFFICULTY_OPTIONS}")
        return v

    @field_validator("feedback_text")
    @classmethod
    def validate_text(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.strip()
            if len(v) < 5:
                raise ValueError("Feedback text must be at least 5 characters")
            if len(v) > 1000:
                raise ValueError("Feedback text too long (max 1000 chars)")
        return v or None


# Returned to student after submit (no student_id)
class FeedbackOut(BaseModel):
    id:                int
    upload_id:         int
    rating_overall:    float
    rating_clarity:    float
    rating_pace:       float
    rating_usefulness: float
    difficulty_level:  Optional[str]
    feedback_text:     Optional[str]
    created_at:        datetime

    class Config:
        from_attributes = True


# Whether student already submitted for a lecture
class FeedbackStatus(BaseModel):
    already_submitted: bool
    upload_id:         int


# Aggregated summary for one lecture (teacher-facing, anonymized)
class LectureFeedbackSummary(BaseModel):
    upload_id:          int
    upload_name:        str
    response_count:     int
    confidence_label:   str          # very_low | low | medium | high | very_high
    confidence_score:   float        # 0.0 – 1.0
    avg_overall:        float
    avg_clarity:        float
    avg_pace:           float
    avg_usefulness:     float
    difficulty_dist:    dict         # {"too_easy": N, "just_right": N, "too_hard": N}
    sentiment_avg:      Optional[float]
    ai_summary:         Optional[str]
    positive_themes:    List[str]
    improvement_areas:  List[str]


# All lectures in a course
class CourseFeedbackSummary(BaseModel):
    course_id:   int
    course_name: str
    lectures:    List[LectureFeedbackSummary]
    total_responses: int
