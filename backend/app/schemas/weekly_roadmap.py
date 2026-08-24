from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class WeeklyRoadmapItem(BaseModel):
    week_number: int
    topic: str
    objectives: Optional[str] = None
    notes: Optional[str] = None


class WeeklyRoadmapCreate(WeeklyRoadmapItem):
    pass


class WeeklyRoadmapUpdate(BaseModel):
    topic: Optional[str] = None
    objectives: Optional[str] = None
    notes: Optional[str] = None
    is_completed: Optional[bool] = None


class WeeklyRoadmapResponse(WeeklyRoadmapItem):
    id: int
    course_id: int
    is_completed: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ── Outline parsing ────────────────────────────────────────────────

class ParsedCLO(BaseModel):
    code: str
    description: str
    weight: float = 1.0


class OutlineParseResponse(BaseModel):
    clos: List[ParsedCLO]
    roadmap: List[WeeklyRoadmapItem]
    raw_text_length: int            # chars extracted, useful for debug


class BulkSaveRoadmapRequest(BaseModel):
    weeks: List[WeeklyRoadmapCreate]
    replace: bool = True            # if True, delete existing roadmap first
