from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel


class CourseObjectiveCreate(BaseModel):
    code: str           # e.g. "CLO-1"
    description: str
    weight: Decimal = Decimal("1.00")


class CourseObjectiveUpdate(BaseModel):
    code: Optional[str] = None
    description: Optional[str] = None
    weight: Optional[Decimal] = None


class CourseObjective(BaseModel):
    id: int
    course_id: int
    code: str
    description: str
    weight: Decimal
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CLOLinkRequest(BaseModel):
    clo_ids: List[int]


class CLOAttainmentItem(BaseModel):
    clo_id: int
    code: str
    description: str
    weight: Decimal
    attainment_pct: float       # 0-100
    total_marks_possible: float
    total_marks_earned: float
    assessment_count: int


class CLOAttainmentResponse(BaseModel):
    course_id: int
    clos: List[CLOAttainmentItem]
