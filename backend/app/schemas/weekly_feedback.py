from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

DIFFICULTY_OPTIONS = {"too_easy", "just_right", "too_hard"}


class WeeklyFeedbackCreate(BaseModel):
    course_id:         int
    week_start:        date          # Monday ISO date, e.g. "2026-05-20"
    rating_overall:    float = Field(..., ge=1.0, le=5.0)
    rating_clarity:    float = Field(..., ge=1.0, le=5.0)
    rating_engagement: float = Field(..., ge=1.0, le=5.0)
    rating_pace:       float = Field(..., ge=1.0, le=5.0)
    difficulty_level:  Optional[str] = None
    feedback_text:     Optional[str] = None

    @field_validator("difficulty_level")
    @classmethod
    def validate_difficulty(cls, v: Optional[str]) -> Optional[str]:
        if v and v not in DIFFICULTY_OPTIONS:
            raise ValueError(f"Must be one of {DIFFICULTY_OPTIONS}")
        return v

    @field_validator("feedback_text")
    @classmethod
    def validate_text(cls, v: Optional[str]) -> Optional[str]:
        if v:
            v = v.strip()
            if len(v) < 5:
                raise ValueError("Feedback must be at least 5 characters")
            if len(v) > 1000:
                raise ValueError("Max 1000 characters")
        return v or None


class WeeklyFeedbackStatus(BaseModel):
    already_submitted: bool
    course_id:         int
    week_start:        date


# Per-week aggregated summary (teacher-facing, anonymized)
class WeekSummary(BaseModel):
    week_start:        date
    week_label:        str            # "Nov 16 – Nov 22, 2025"
    response_count:    int
    confidence_label:  str            # none | very_low | low | medium | high | very_high
    confidence_score:  float
    avg_overall:       float
    avg_clarity:       float
    avg_engagement:    float
    avg_pace:          float
    difficulty_dist:   dict           # {"too_easy": N, "just_right": N, "too_hard": N}
    sentiment_avg:     Optional[float]
    ai_summary:        Optional[str]
    strengths:         List[str]
    improvement_areas: List[str]


# Full course view
class CourseWeeklyFeedbackView(BaseModel):
    course_id:       int
    course_name:     str
    total_responses: int
    weeks_with_data: int
    overall_avg:     float
    weeks:           List[WeekSummary]
