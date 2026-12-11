"""Who is looking at this response, for fields that only some viewers may see.

The course ``meeting_url`` is shown only to the course's teacher, admins of the institution and
students enrolled in that course. Course objects are serialised in many places (catalogue,
my courses, registrations ...), so the rule is applied once, in the ``Course`` response schema,
using a request-scoped context variable set by ``bind_viewer`` in the courses router. With no
viewer bound the link is always hidden (fail closed).
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import FrozenSet, Optional


@dataclass(frozen=True)
class Viewer:
    user_id: int
    role: str  # "Admin" | "Faculty" | "Student"
    enrolled_course_ids: FrozenSet[int] = frozenset()


_viewer: ContextVar[Optional[Viewer]] = ContextVar("response_viewer", default=None)


def set_viewer(viewer: Optional[Viewer]) -> None:
    _viewer.set(viewer)


def get_viewer() -> Optional[Viewer]:
    return _viewer.get()


def can_see_meeting_url(course_id: Optional[int], instructor_id: Optional[int]) -> bool:
    viewer = _viewer.get()
    if viewer is None:
        return False
    if viewer.role == "Admin":
        return True
    if viewer.role == "Faculty":
        return instructor_id is not None and instructor_id == viewer.user_id
    if viewer.role == "Student":
        return course_id is not None and course_id in viewer.enrolled_course_ids
    return False
