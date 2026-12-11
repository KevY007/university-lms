"""Derived notification feed.

There is no notification table: items are computed from real data for the caller's role, newest
first, and ``users.notifications_seen_at`` is the read marker (an item is *unread* when it is newer
than the marker). Ids are stable strings so a client can de-duplicate. Drafts never appear for
students. Nothing is sent by email.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.functions.insights import aware, display_name, now_utc
from app.core.visibility import DRAFT
from app.models.announcement import Announcement
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.course import Course
from app.models.institution import AiUsage, Institution
from app.models.plagiarism import PlagiarismCheck
from app.models.quiz import Quiz, QuizSubmission
from app.models.registered_course import RegisteredCourse
from app.models.user import User
from app.utils.constant.globals import UserRole

WINDOW_DAYS = 30        # how far back items are considered
NEW_ITEM_DAYS = 14      # "newly published" window
DUE_SOON_DAYS = 3
MAX_ITEMS = 500
AI_WARNING_PCT = 80.0


def _item(id_: str, kind: str, title: str, body: str, created_at, course_id=None, href_hint=None) -> dict:
    return {
        "id": id_, "kind": kind, "title": title, "body": body, "course_id": course_id,
        "href_hint": href_hint, "created_at": aware(created_at),
    }


def _course_names(db: Session, ids) -> Dict[int, str]:
    ids = list(set(ids))
    if not ids:
        return {}
    return {cid: name for cid, name in db.query(Course.id, Course.name).filter(Course.id.in_(ids)).all()}


def build_feed(db: Session, user: User, limit: int = 20) -> List[dict]:
    if user.role == UserRole.STUDENT:
        items = _student_items(db, user)
    elif user.role == UserRole.FACULTY:
        items = _teacher_items(db, user)
    else:
        items = _admin_items(db, user)
    items.sort(key=lambda i: i["created_at"], reverse=True)
    seen = aware(getattr(user, "notifications_seen_at", None))
    for item in items:
        item["unread"] = seen is None or item["created_at"] > seen
    return items[: min(limit, MAX_ITEMS)]


def unread_count(db: Session, user: User) -> int:
    return sum(1 for i in build_feed(db, user, MAX_ITEMS) if i["unread"])


def mark_seen(db: Session, user: User) -> datetime:
    stamp = now_utc()
    db.query(User).filter(User.id == user.id).update({"notifications_seen_at": stamp}, synchronize_session=False)
    db.commit()
    db.refresh(user)
    return stamp


# ── students ──────────────────────────────────────────────────────────────────

def _student_items(db: Session, user: User) -> List[dict]:
    now = now_utc()
    since = now - timedelta(days=WINDOW_DAYS)
    new_since = now - timedelta(days=NEW_ITEM_DAYS)
    course_ids = [cid for (cid,) in db.query(RegisteredCourse.course_id).filter(RegisteredCourse.user_id == user.id).all()]
    if not course_ids:
        return []
    names = _course_names(db, course_ids)
    items: List[dict] = []

    for a in db.query(Announcement).filter(Announcement.course_id.in_(course_ids), Announcement.created_at >= since).all():
        items.append(_item(f"announcement:{a.id}", "announcement", a.title, f"New announcement in {names.get(a.course_id, 'your course')}", a.created_at, a.course_id, f"/courses/{a.course_id}?tab=overview"))

    assignments = db.query(Assignment).filter(Assignment.course_id.in_(course_ids), Assignment.status != DRAFT).all()
    quizzes = db.query(Quiz).filter(Quiz.course_id.in_(course_ids), Quiz.status != DRAFT).all()
    my_a = {s.assignment_id: s for s in db.query(AssignmentSubmission).filter(AssignmentSubmission.student_id == user.id)}
    my_q = {s.quiz_id: s for s in db.query(QuizSubmission).filter(QuizSubmission.student_id == user.id)}

    for a in assignments:
        created = aware(a.created_at)
        if created and created >= new_since:
            items.append(_item(f"assignment:{a.id}:published", "assignment_published", a.title, f"New assignment in {names.get(a.course_id)}", created, a.course_id, f"/courses/{a.course_id}?tab=work"))
        deadline = aware(a.deadline)
        if a.id not in my_a and now < deadline <= now + timedelta(days=DUE_SOON_DAYS):
            items.append(_item(f"due:assignment:{a.id}", "due_soon", f"Due soon: {a.title}", f"{names.get(a.course_id)} · due {deadline:%a %d %b, %H:%M} UTC", max(created or deadline, deadline - timedelta(days=DUE_SOON_DAYS)), a.course_id, f"/courses/{a.course_id}?tab=work"))
        sub = my_a.get(a.id)
        if sub and sub.grade is not None and sub.graded_at and aware(sub.graded_at) >= since:
            pct = float(sub.grade) / float(a.total_marks) * 100.0 if a.total_marks else 0.0
            items.append(_item(f"graded:assignment:{sub.id}", "graded", f"Graded: {a.title}", f"{names.get(a.course_id)} · {pct:.0f}%", sub.graded_at, a.course_id, f"/courses/{a.course_id}?tab=work"))

    for q in quizzes:
        created = aware(q.created_at)
        if created and created >= new_since:
            items.append(_item(f"quiz:{q.id}:published", "quiz_published", q.title, f"New quiz in {names.get(q.course_id)}", created, q.course_id, f"/courses/{q.course_id}?tab=work"))
        deadline = aware(q.deadline)
        if q.id not in my_q and now < deadline <= now + timedelta(days=DUE_SOON_DAYS):
            items.append(_item(f"due:quiz:{q.id}", "due_soon", f"Due soon: {q.title}", f"{names.get(q.course_id)} · due {deadline:%a %d %b, %H:%M} UTC", max(created or deadline, deadline - timedelta(days=DUE_SOON_DAYS)), q.course_id, f"/courses/{q.course_id}?tab=work"))
        sub = my_q.get(q.id)
        if sub and sub.graded_at and sub.total_score is not None and aware(sub.graded_at) >= since:
            pct = float(sub.total_score) / float(q.total_marks) * 100.0 if q.total_marks else 0.0
            items.append(_item(f"graded:quiz:{sub.id}", "graded", f"Graded: {q.title}", f"{names.get(q.course_id)} · {pct:.0f}%", sub.graded_at, q.course_id, f"/courses/{q.course_id}?tab=work"))
    return items


# ── teachers ──────────────────────────────────────────────────────────────────

def _teacher_items(db: Session, user: User) -> List[dict]:
    now = now_utc()
    since = now - timedelta(days=WINDOW_DAYS)
    courses = db.query(Course).filter(Course.instructor_id == user.id).all()
    if not courses:
        return []
    ids = [c.id for c in courses]
    names = {c.id: c.name for c in courses}
    items: List[dict] = []

    for a in db.query(Announcement).filter(Announcement.course_id.in_(ids), Announcement.created_at >= since, Announcement.author_id != user.id).all():
        items.append(_item(f"announcement:{a.id}", "announcement", a.title, f"Posted in {names[a.course_id]}", a.created_at, a.course_id, f"/courses/{a.course_id}?tab=overview"))

    rows = (
        db.query(Assignment.id, Assignment.title, Assignment.course_id, func.count(AssignmentSubmission.id), func.max(AssignmentSubmission.submission_time))
        .join(AssignmentSubmission, AssignmentSubmission.assignment_id == Assignment.id)
        .filter(Assignment.course_id.in_(ids), Assignment.status != DRAFT, AssignmentSubmission.grade.is_(None))
        .group_by(Assignment.id, Assignment.title, Assignment.course_id)
        .all()
    )
    for aid, title, cid, n, latest in rows:
        items.append(_item(f"grading:assignment:{aid}", "needs_grading", f"{n} submission{'s' if n != 1 else ''} to grade", f"{title} · {names[cid]}", latest, cid, f"/courses/{cid}/assignments/{aid}"))

    flagged = (
        db.query(Assignment.id, Assignment.title, Assignment.course_id, func.count(func.distinct(PlagiarismCheck.submission_id)), func.max(PlagiarismCheck.created_at))
        .join(AssignmentSubmission, AssignmentSubmission.assignment_id == Assignment.id)
        .join(PlagiarismCheck, PlagiarismCheck.submission_id == AssignmentSubmission.id)
        .filter(Assignment.course_id.in_(ids), PlagiarismCheck.flagged.is_(True))
        .group_by(Assignment.id, Assignment.title, Assignment.course_id)
        .all()
    )
    for aid, title, cid, n, latest in flagged:
        items.append(_item(f"plagiarism:assignment:{aid}", "plagiarism_flag", f"{n} possible match{'es' if n != 1 else ''} in {title}", names[cid], latest, cid, f"/courses/{cid}/assignments/{aid}"))

    drafts = (
        db.query(func.count(Assignment.id)).filter(Assignment.course_id.in_(ids), Assignment.status == DRAFT).scalar() or 0
    ) + (db.query(func.count(Quiz.id)).filter(Quiz.course_id.in_(ids), Quiz.status == DRAFT).scalar() or 0)
    if drafts:
        newest = max(
            [d for (d,) in db.query(func.max(Assignment.created_at)).filter(Assignment.course_id.in_(ids), Assignment.status == DRAFT).all() if d]
            + [d for (d,) in db.query(func.max(Quiz.created_at)).filter(Quiz.course_id.in_(ids), Quiz.status == DRAFT).all() if d],
            key=aware, default=now,
        )
        items.append(_item("drafts:waiting", "drafts_waiting", f"{drafts} draft{'s' if drafts != 1 else ''} waiting for your review", "AI-written work stays hidden from students until you publish it", newest, None, "/courses"))
    return items


# ── admins ────────────────────────────────────────────────────────────────────

def _admin_items(db: Session, user: User) -> List[dict]:
    now = now_utc()
    items: List[dict] = []
    since = now - timedelta(days=NEW_ITEM_DAYS)
    joined = (
        db.query(func.count(User.id), func.max(User.created_at)).filter(User.created_at >= since, User.role != UserRole.ADMIN).first()
    )
    if joined and joined[0]:
        n, latest = joined
        items.append(_item("members:joined", "members_joined", f"{n} new member{'s' if n != 1 else ''} in the last {NEW_ITEM_DAYS} days", "See the Members page", latest, None, "/users"))

    from app.core.tenancy import unscoped

    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == user.institution_id).first()
    if inst and inst.ai_daily_quota:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        used, last = (
            db.query(func.count(AiUsage.id), func.max(AiUsage.created_at)).filter(AiUsage.created_at >= start).first()
        )
        if used and used / inst.ai_daily_quota * 100.0 >= AI_WARNING_PCT:
            items.append(_item(f"ai-quota:{start:%Y-%m-%d}", "ai_quota_warning", "AI allowance almost used up", f"{used} of {inst.ai_daily_quota} calls used today", last, None, "/dashboard/admin/settings"))

    # courses near capacity this term
    counts = dict(db.query(RegisteredCourse.course_id, func.count(RegisteredCourse.id)).group_by(RegisteredCourse.course_id).all())
    for c in db.query(Course).filter(Course.is_active.is_(True)).all():
        seats = c.max_seats or 0
        if seats and counts.get(c.id, 0) >= seats:
            items.append(_item(f"full:course:{c.id}", "course_full", f"{c.name} is full", f"{counts[c.id]} of {seats} seats taken", c.updated_at or c.created_at, c.id, f"/courses/{c.id}"))
    return items
