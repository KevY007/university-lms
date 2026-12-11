"""Analytics for admins, teachers and students.

Everything is read-only and aggregated in SQL where it matters. Sessions are tenant-scoped
automatically, so these functions never need to mention the institution; teacher/student views
are further narrowed by the caller's role in the router. Draft quizzes and assignments are
excluded from every number (see ``app/core/visibility.py``).
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session

from app.core.tenancy import unscoped
from app.core.visibility import DRAFT
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.audit_log import AuditLog
from app.models.announcement import Announcement
from app.models.chat import ChatMessage, ChatSession
from app.models.course import Course, CourseSchedule
from app.models.course_upload import CourseUpload
from app.models.institution import AiUsage, Institution
from app.models.plagiarism import PlagiarismCheck
from app.models.quiz import Quiz, QuizQuestion, QuizSubmission, QuizSubmissionAnswer
from app.models.registered_course import RegisteredCourse
from app.models.room import Room
from app.models.semester_config import SemesterConfig
from app.models.user import User
from app.schemas import insights as S
from app.utils.constant.globals import UserRole

# ── constants ─────────────────────────────────────────────────────────────────

ROOM_DAY_START = 8   # booking window used for utilisation: 08:00 ...
ROOM_DAY_END = 18    # ... to 18:00,
ROOM_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
ROOM_HOURS_PER_WEEK = (ROOM_DAY_END - ROOM_DAY_START) * len(ROOM_DAYS)

LOW_AVERAGE_PCT = 50.0
INACTIVE_DAYS = 14
GRADE_BUCKETS = [(0, 39), (40, 49), (50, 59), (60, 69), (70, 79), (80, 89), (90, 100)]
ACTIVITY_ACTIONS = ("LOGIN", "SESSION")
MIN_PEERS_FOR_AVERAGE = 3   # a course average is only shown when at least this many students are graded


# ── helpers ───────────────────────────────────────────────────────────────────

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def to_date(value) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def display_name(user: Optional[User]) -> str:
    if user is None:
        return "Unknown"
    name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return name or user.email


def pct(numerator: float, denominator: float, digits: int = 1) -> float:
    return round(numerator / denominator * 100.0, digits) if denominator else 0.0


def _day_range(start: datetime, end: datetime) -> List[date]:
    days = []
    cursor = start.date()
    while cursor <= end.date():
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def resolve_range(db: Session, key: str) -> S.RangeInfo:
    """30d / 90d / term. "term" runs from the earliest course of the current term to today."""
    end = now_utc()
    today = end.replace(hour=0, minute=0, second=0, microsecond=0)
    if key == "term":
        cfg = db.query(SemesterConfig).first()
        start = None
        if cfg:
            first = (
                db.query(func.min(Course.created_at))
                .filter(Course.semester == cfg.current_semester, Course.year == cfg.current_year)
                .scalar()
            )
            start = aware(first)
        if start is None or start >= end:
            start = today - timedelta(days=119)
        start = max(start.replace(hour=0, minute=0, second=0, microsecond=0), today - timedelta(days=365))
    else:
        n = {"30d": 30, "90d": 90}[key]
        start = today - timedelta(days=n - 1)
    return S.RangeInfo(key=key, start=start, end=end, days=(today - start).days + 1)


# ═════════════════════════════════════════════════════════════════════════════
# Institution (admin)
# ═════════════════════════════════════════════════════════════════════════════

def institution_insights(db: Session, institution_id: int, range_key: str) -> S.InstitutionInsights:
    rng = resolve_range(db, range_key)
    start, end = rng.start, rng.end

    return S.InstitutionInsights(
        range=rng,
        generated_at=now_utc(),
        headline=_headline(db, start),
        enrolment_by_course=_enrolment_by_course(db),
        enrolment_trend=_enrolment_trend(db, start, end),
        active_users=_active_users(db, start, end),
        room_utilisation=_room_utilisation(db),
        work=_work_backlog(db, start),
        ai_usage=_ai_usage(db, institution_id, start, end),
        quiet_courses=_quiet_courses(db, start),
    )


def _headline(db: Session, start: datetime) -> S.InstitutionHeadline:
    roles = dict(
        db.query(User.role, func.count(User.id)).filter(User.is_active.is_(True)).group_by(User.role).all()
    )
    inactive = db.query(func.count(User.id)).filter(User.is_active.is_(False)).scalar() or 0
    active_courses = db.query(func.count(Course.id)).filter(Course.is_active.is_(True)).scalar() or 0
    enrolments = (
        db.query(func.count(RegisteredCourse.id))
        .join(Course, Course.id == RegisteredCourse.course_id)
        .filter(Course.is_active.is_(True))
        .scalar()
        or 0
    )
    assignments = db.query(func.count(Assignment.id)).filter(Assignment.status != DRAFT).scalar() or 0
    quizzes = db.query(func.count(Quiz.id)).filter(Quiz.status != DRAFT).scalar() or 0
    subs = (
        (db.query(func.count(AssignmentSubmission.id)).filter(AssignmentSubmission.submission_time >= start).scalar() or 0)
        + (db.query(func.count(QuizSubmission.id)).filter(QuizSubmission.submission_time >= start).scalar() or 0)
    )
    ai_calls = db.query(func.count(AiUsage.id)).filter(AiUsage.created_at >= start).scalar() or 0
    return S.InstitutionHeadline(
        students=roles.get(UserRole.STUDENT, 0),
        teachers=roles.get(UserRole.FACULTY, 0),
        admins=roles.get(UserRole.ADMIN, 0),
        inactive_members=inactive,
        active_courses=active_courses,
        enrolments=enrolments,
        published_assignments=assignments,
        published_quizzes=quizzes,
        submissions_in_range=subs,
        ai_calls_in_range=ai_calls,
    )


def _enrolment_by_course(db: Session) -> List[S.CourseFill]:
    counts = dict(
        db.query(RegisteredCourse.course_id, func.count(RegisteredCourse.id)).group_by(RegisteredCourse.course_id).all()
    )
    rows = (
        db.query(Course, User)
        .join(User, User.id == Course.instructor_id)
        .filter(Course.is_active.is_(True))
        .all()
    )
    out = []
    for course, teacher in rows:
        seats = course.max_seats or 0
        enrolled = counts.get(course.id, 0)
        out.append(
            S.CourseFill(
                course_id=course.id,
                name=course.name,
                instructor_name=display_name(teacher),
                semester=course.semester,
                year=course.year,
                seats=seats,
                enrolled=enrolled,
                fill_pct=pct(enrolled, seats),
            )
        )
    out.sort(key=lambda c: (-c.fill_pct, c.name))
    return out[:60]


def _enrolment_trend(db: Session, start: datetime, end: datetime) -> List[S.EnrolmentPoint]:
    before = db.query(func.count(RegisteredCourse.id)).filter(RegisteredCourse.created_at < start).scalar() or 0
    per_day = {
        to_date(d): n
        for d, n in db.query(func.date(RegisteredCourse.created_at), func.count(RegisteredCourse.id))
        .filter(RegisteredCourse.created_at >= start)
        .group_by(func.date(RegisteredCourse.created_at))
        .all()
    }
    points, running = [], before
    for day in _day_range(start, end):
        new = per_day.get(day, 0)
        running += new
        points.append(S.EnrolmentPoint(date=day, new=new, cumulative=running))
    return points


def _active_users(db: Session, start: datetime, end: datetime) -> S.ActiveUsers:
    pairs = (
        db.query(func.date(AuditLog.created_at), AuditLog.user_id)
        .filter(
            AuditLog.created_at >= start,
            AuditLog.action.in_(ACTIVITY_ACTIONS),
            AuditLog.user_id.isnot(None),
        )
        .distinct()
        .all()
    )
    by_day: Dict[date, set] = defaultdict(set)
    by_week: Dict[date, set] = defaultdict(set)
    everyone: set = set()
    for day_raw, uid in pairs:
        day = to_date(day_raw)
        by_day[day].add(uid)
        by_week[_week_start(day)].add(uid)
        everyone.add(uid)
    days = _day_range(start, end)
    daily = [S.DailyUsers(date=d, users=len(by_day.get(d, ()))) for d in days]
    weeks = sorted({_week_start(d) for d in days})
    weekly = [S.WeeklyUsers(week_start=w, users=len(by_week.get(w, ()))) for w in weeks]
    avg = round(sum(p.users for p in daily) / len(daily), 1) if daily else 0.0
    return S.ActiveUsers(daily=daily, weekly=weekly, daily_average=avg, distinct_in_range=len(everyone))


_TIME = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")


def slot_hours(schedule_time: str) -> float:
    m = _TIME.match(schedule_time or "")
    if not m:
        return 0.0
    h1, m1, h2, m2 = (int(x) for x in m.groups())
    hours = (h2 * 60 + m2 - (h1 * 60 + m1)) / 60.0
    return hours if hours > 0 else 0.0


def _room_utilisation(db: Session) -> S.RoomUtilisation:
    cfg = db.query(SemesterConfig).first()
    q = (
        db.query(CourseSchedule.room_id, CourseSchedule.day, CourseSchedule.schedule_time)
        .join(Course, Course.id == CourseSchedule.course_id)
        .filter(Course.is_active.is_(True), CourseSchedule.room_id.isnot(None))
    )
    if cfg:
        q = q.filter(Course.semester == cfg.current_semester, Course.year == cfg.current_year)
    booked: Dict[int, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    slots: Counter = Counter()
    for room_id, day, schedule_time in q.all():
        booked[room_id][day] += slot_hours(schedule_time)
        slots[room_id] += 1
    rooms = db.query(Room).filter(Room.is_active.is_(True)).order_by(Room.name).all()
    out = []
    for room in rooms:
        by_day = {d: round(booked[room.id].get(d, 0.0), 2) for d in ROOM_DAYS}
        total = round(sum(by_day.values()), 2)
        out.append(
            S.RoomUsage(
                room_id=room.id,
                name=room.name,
                room_type=room.room_type,
                capacity=room.capacity,
                booked_slots=slots.get(room.id, 0),
                booked_hours_per_week=total,
                available_hours_per_week=float(ROOM_HOURS_PER_WEEK),
                utilisation_pct=min(100.0, pct(total, ROOM_HOURS_PER_WEEK)),
                hours_by_day=by_day,
            )
        )
    overall = pct(sum(r.booked_hours_per_week for r in out), ROOM_HOURS_PER_WEEK * len(out)) if out else 0.0
    return S.RoomUtilisation(
        rooms=sorted(out, key=lambda r: -r.utilisation_pct),
        overall_pct=min(100.0, overall),
        day_window=f"{ROOM_DAY_START:02d}:00-{ROOM_DAY_END:02d}:00, {ROOM_DAYS[0]}-{ROOM_DAYS[-1]}",
    )


def _work_backlog(db: Session, start: datetime) -> S.WorkBacklog:
    ungraded = (
        db.query(func.count(AssignmentSubmission.id))
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(AssignmentSubmission.grade.is_(None), Assignment.status != DRAFT)
        .scalar()
        or 0
    )
    graded_in_range = (
        db.query(func.count(AssignmentSubmission.id)).filter(AssignmentSubmission.graded_at >= start).scalar() or 0
    )
    submissions_in_range = (
        db.query(func.count(AssignmentSubmission.id)).filter(AssignmentSubmission.submission_time >= start).scalar() or 0
    )
    pairs = (
        db.query(AssignmentSubmission.submission_time, AssignmentSubmission.graded_at)
        .filter(AssignmentSubmission.graded_at >= start, AssignmentSubmission.graded_at.isnot(None))
        .limit(5000)
        .all()
    )
    hours = [
        (aware(g) - aware(s)).total_seconds() / 3600.0 for s, g in pairs if s is not None and g is not None and g >= s
    ]
    turnaround = round(sum(hours) / len(hours), 1) if hours else None

    rows = (
        db.query(
            Assignment.id,
            Assignment.title,
            Course.id,
            Course.name,
            func.count(AssignmentSubmission.id),
            func.min(AssignmentSubmission.submission_time),
        )
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .join(Course, Course.id == Assignment.course_id)
        .filter(AssignmentSubmission.grade.is_(None), Assignment.status != DRAFT)
        .group_by(Assignment.id, Assignment.title, Course.id, Course.name)
        .order_by(func.min(AssignmentSubmission.submission_time))
        .limit(5)
        .all()
    )
    now = now_utc()
    oldest = [
        S.OldestUngraded(
            assignment_id=aid, title=title, course_id=cid, course_name=cname, waiting=n,
            oldest_submitted_at=aware(first),
            waiting_days=round((now - aware(first)).total_seconds() / 86400.0, 1),
        )
        for aid, title, cid, cname, n, first in rows
    ]
    return S.WorkBacklog(
        ungraded_submissions=ungraded,
        graded_in_range=graded_in_range,
        submissions_in_range=submissions_in_range,
        average_grading_turnaround_hours=turnaround,
        oldest_ungraded=oldest,
    )


def _ai_usage(db: Session, institution_id: int, start: datetime, end: datetime) -> S.AiUsageInsight:
    from app.api.functions.institution import ai_calls_since, utc_day_start

    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == institution_id).first()
    used_today = ai_calls_since(db, institution_id, utc_day_start())
    by_task = [
        S.CountByLabel(label=task, count=n)
        for task, n in db.query(AiUsage.task, func.count(AiUsage.id))
        .filter(AiUsage.created_at >= start)
        .group_by(AiUsage.task)
        .order_by(func.count(AiUsage.id).desc())
        .all()
    ]
    per_day = {
        to_date(d): n
        for d, n in db.query(func.date(AiUsage.created_at), func.count(AiUsage.id))
        .filter(AiUsage.created_at >= start)
        .group_by(func.date(AiUsage.created_at))
        .all()
    }
    quota = inst.ai_daily_quota if inst else None
    return S.AiUsageInsight(
        enabled=bool(inst and inst.ai_enabled and inst.ai_admin_enabled),
        daily_quota=quota,
        used_today=used_today,
        quota_used_pct=pct(used_today, quota) if quota else None,
        in_range=sum(per_day.values()),
        by_task=by_task,
        by_day=[S.DailyCount(date=d, count=per_day.get(d, 0)) for d in _day_range(start, end)],
    )


def _quiet_courses(db: Session, start: datetime) -> List[S.QuietCourse]:
    """Active courses with no activity (logs, submissions, announcements, uploads) since ``start``."""
    last: Dict[int, datetime] = {}

    def fold(rows: Iterable[Tuple[int, Optional[datetime]]]) -> None:
        for cid, ts in rows:
            ts = aware(ts)
            if cid is not None and ts is not None and (cid not in last or ts > last[cid]):
                last[cid] = ts

    fold(db.query(AuditLog.course_id, func.max(AuditLog.created_at)).filter(AuditLog.course_id.isnot(None)).group_by(AuditLog.course_id).all())
    fold(
        db.query(Assignment.course_id, func.max(AssignmentSubmission.submission_time))
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .group_by(Assignment.course_id)
        .all()
    )
    fold(db.query(Announcement.course_id, func.max(Announcement.created_at)).group_by(Announcement.course_id).all())
    fold(db.query(CourseUpload.course_id, func.max(CourseUpload.upload_time)).group_by(CourseUpload.course_id).all())

    counts = dict(
        db.query(RegisteredCourse.course_id, func.count(RegisteredCourse.id)).group_by(RegisteredCourse.course_id).all()
    )
    rows = db.query(Course, User).join(User, User.id == Course.instructor_id).filter(Course.is_active.is_(True)).all()
    quiet = [
        S.QuietCourse(
            course_id=c.id, name=c.name, instructor_name=display_name(t), enrolled=counts.get(c.id, 0),
            last_activity=last.get(c.id),
        )
        for c, t in rows
        if last.get(c.id) is None or last[c.id] < start
    ]
    quiet.sort(key=lambda q: (q.last_activity is not None, q.last_activity or now_utc()))
    return quiet[:10]


# ═════════════════════════════════════════════════════════════════════════════
# Course (teacher / admin)
# ═════════════════════════════════════════════════════════════════════════════

def _empty_if_none(ids: List[int]) -> List[int]:
    return ids or [-1]


def course_insights(db: Session, course: Course, range_key: str) -> S.CourseInsights:
    rng = resolve_range(db, range_key)
    now = now_utc()

    teacher = db.query(User).filter(User.id == course.instructor_id).first()
    student_rows = (
        db.query(User)
        .join(RegisteredCourse, RegisteredCourse.user_id == User.id)
        .filter(RegisteredCourse.course_id == course.id, User.role == UserRole.STUDENT)
        .all()
    )
    students = {u.id: u for u in student_rows}
    student_ids = _empty_if_none(list(students))
    expected = len(students)

    assignments = (
        db.query(Assignment).filter(Assignment.course_id == course.id, Assignment.status != DRAFT).order_by(Assignment.deadline).all()
    )
    quizzes = db.query(Quiz).filter(Quiz.course_id == course.id, Quiz.status != DRAFT).order_by(Quiz.deadline).all()
    drafts_hidden = (
        (db.query(func.count(Assignment.id)).filter(Assignment.course_id == course.id, Assignment.status == DRAFT).scalar() or 0)
        + (db.query(func.count(Quiz.id)).filter(Quiz.course_id == course.id, Quiz.status == DRAFT).scalar() or 0)
    )

    a_ids = _empty_if_none([a.id for a in assignments])
    q_ids = _empty_if_none([q.id for q in quizzes])

    # per-assignment aggregates in one query
    a_stats = {
        row[0]: row
        for row in db.query(
            AssignmentSubmission.assignment_id,
            func.count(AssignmentSubmission.id),
            func.sum(case((AssignmentSubmission.grade.isnot(None), 1), else_=0)),
            func.avg(AssignmentSubmission.grade),
        )
        .filter(AssignmentSubmission.assignment_id.in_(a_ids), AssignmentSubmission.student_id.in_(student_ids))
        .group_by(AssignmentSubmission.assignment_id)
        .all()
    }
    late_counts = dict(
        db.query(AssignmentSubmission.assignment_id, func.count(AssignmentSubmission.id))
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(
            AssignmentSubmission.assignment_id.in_(a_ids),
            AssignmentSubmission.student_id.in_(student_ids),
            AssignmentSubmission.submission_time > Assignment.deadline,
        )
        .group_by(AssignmentSubmission.assignment_id)
        .all()
    )
    flagged_by_assignment = dict(
        db.query(AssignmentSubmission.assignment_id, func.count(func.distinct(PlagiarismCheck.submission_id)))
        .join(PlagiarismCheck, PlagiarismCheck.submission_id == AssignmentSubmission.id)
        .filter(AssignmentSubmission.assignment_id.in_(a_ids), PlagiarismCheck.flagged.is_(True))
        .group_by(AssignmentSubmission.assignment_id)
        .all()
    )
    highest_sim = (
        db.query(func.max(PlagiarismCheck.similarity_score))
        .join(AssignmentSubmission, AssignmentSubmission.id == PlagiarismCheck.submission_id)
        .filter(AssignmentSubmission.assignment_id.in_(a_ids))
        .scalar()
    )

    assignment_items: List[S.AssignmentInsight] = []
    for a in assignments:
        row = a_stats.get(a.id)
        submitted = row[1] if row else 0
        graded = int(row[2] or 0) if row else 0
        avg_grade = float(row[3]) if row and row[3] is not None else None
        total = float(a.total_marks or 0)
        assignment_items.append(
            S.AssignmentInsight(
                id=a.id, title=a.title, deadline=aware(a.deadline), total_marks=total, expected=expected,
                submitted=submitted, submission_rate_pct=pct(submitted, expected), late=late_counts.get(a.id, 0),
                graded=graded, average_pct=pct(avg_grade, total) if avg_grade is not None and total else None,
                plagiarism_flagged=flagged_by_assignment.get(a.id, 0), plagiarism_checked=bool(a.requires_typed_plagiarism),
            )
        )

    # quizzes: attempts, average, per-question correctness
    q_stats = {
        row[0]: row
        for row in db.query(QuizSubmission.quiz_id, func.count(QuizSubmission.id), func.avg(QuizSubmission.total_score))
        .filter(QuizSubmission.quiz_id.in_(q_ids), QuizSubmission.student_id.in_(student_ids))
        .group_by(QuizSubmission.quiz_id)
        .all()
    }
    question_rows = (
        db.query(
            QuizQuestion.id, QuizQuestion.quiz_id, QuizQuestion.question_text,
            func.count(QuizSubmissionAnswer.id),
            func.sum(case((QuizSubmissionAnswer.is_correct.is_(True), 1), else_=0)),
        )
        .join(QuizSubmissionAnswer, QuizSubmissionAnswer.question_id == QuizQuestion.id)
        .join(QuizSubmission, QuizSubmission.id == QuizSubmissionAnswer.submission_id)
        .filter(QuizQuestion.quiz_id.in_(q_ids), QuizSubmission.student_id.in_(student_ids))
        .group_by(QuizQuestion.id, QuizQuestion.quiz_id, QuizQuestion.question_text)
        .all()
    )
    quiz_titles = {q.id: q.title for q in quizzes}
    questions_by_quiz: Dict[int, List[S.HardQuestion]] = defaultdict(list)
    for qid, quiz_id, text, answered, correct in question_rows:
        if answered:
            questions_by_quiz[quiz_id].append(
                S.HardQuestion(
                    question_id=qid, quiz_id=quiz_id, quiz_title=quiz_titles.get(quiz_id, ""),
                    text=(text or "")[:200], answered=answered, correct_pct=pct(int(correct or 0), answered),
                )
            )
    quiz_items: List[S.QuizInsight] = []
    for q in quizzes:
        row = q_stats.get(q.id)
        attempts = row[1] if row else 0
        avg_score = float(row[2]) if row and row[2] is not None else None
        total = float(q.total_marks or 0)
        hard = sorted(questions_by_quiz.get(q.id, []), key=lambda h: (h.correct_pct, -h.answered))[:3]
        quiz_items.append(
            S.QuizInsight(
                id=q.id, title=q.title, deadline=aware(q.deadline), total_marks=total, expected=expected, attempts=attempts,
                attempt_rate_pct=pct(attempts, expected),
                average_pct=pct(avg_score, total) if avg_score is not None and total else None,
                hardest_questions=hard,
            )
        )
    all_hard = sorted(
        (h for items in questions_by_quiz.values() for h in items if h.answered >= 2),
        key=lambda h: (h.correct_pct, -h.answered),
    )[:5]

    # per-student percentages (every graded item)
    per_student: Dict[int, List[float]] = defaultdict(list)
    for sid, grade, total in (
        db.query(AssignmentSubmission.student_id, AssignmentSubmission.grade, Assignment.total_marks)
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(AssignmentSubmission.assignment_id.in_(a_ids), AssignmentSubmission.grade.isnot(None), AssignmentSubmission.student_id.in_(student_ids))
        .all()
    ):
        if total:
            per_student[sid].append(float(grade) / float(total) * 100.0)
    for sid, score, total in (
        db.query(QuizSubmission.student_id, QuizSubmission.total_score, Quiz.total_marks)
        .join(Quiz, Quiz.id == QuizSubmission.quiz_id)
        .filter(QuizSubmission.quiz_id.in_(q_ids), QuizSubmission.total_score.isnot(None), QuizSubmission.student_id.in_(student_ids))
        .all()
    ):
        if total:
            per_student[sid].append(float(score) / float(total) * 100.0)
    student_avg = {sid: sum(v) / len(v) for sid, v in per_student.items() if v}
    averages = list(student_avg.values())
    buckets = [
        S.GradeBucket(
            label=f"{lo}-{hi}", min_pct=lo, max_pct=hi,
            count=sum(1 for a in averages if lo <= round(a) <= hi),
        )
        for lo, hi in GRADE_BUCKETS
    ]
    distribution = S.GradeDistribution(
        buckets=buckets,
        graded_students=len(averages),
        average_pct=round(sum(averages) / len(averages), 1) if averages else None,
        median_pct=round(statistics.median(averages), 1) if averages else None,
    )

    at_risk = _at_risk(db, students, assignments, quizzes, student_avg, per_student, now)
    engagement = _engagement(db, course.id, student_ids, rng)
    tutor = _tutor_usage(db, course.id, student_ids, rng.start)

    plagiarism = S.PlagiarismSummary(
        assignments_checked=sum(1 for a in assignments if a.requires_typed_plagiarism),
        flagged_submissions=sum(flagged_by_assignment.values()),
        highest_similarity_pct=round(float(highest_sim), 1) if highest_sim is not None else None,
    )
    return S.CourseInsights(
        range=rng,
        generated_at=now,
        course=S.CourseSummary(
            id=course.id, name=course.name, instructor_name=display_name(teacher), enrolled=expected,
            semester=course.semester, year=course.year,
        ),
        drafts_hidden=drafts_hidden,
        grade_distribution=distribution,
        assignments=assignment_items,
        quizzes=quiz_items,
        hardest_questions=all_hard,
        at_risk=at_risk,
        engagement=engagement,
        plagiarism=plagiarism,
        tutor=tutor,
    )


def _at_risk(db, students, assignments, quizzes, student_avg, per_student, now) -> List[S.AtRiskStudent]:
    if not students:
        return []
    past_due_assignments = [a.id for a in assignments if aware(a.deadline) < now]
    past_due_quizzes = [q.id for q in quizzes if aware(q.deadline) < now]
    due_so_far = len(past_due_assignments) + len(past_due_quizzes)
    submitted_assignments: Dict[int, int] = defaultdict(int)
    submitted_quizzes: Dict[int, int] = defaultdict(int)
    if past_due_assignments:
        for sid, n in (
            db.query(AssignmentSubmission.student_id, func.count(AssignmentSubmission.id))
            .filter(AssignmentSubmission.assignment_id.in_(past_due_assignments))
            .group_by(AssignmentSubmission.student_id)
            .all()
        ):
            submitted_assignments[sid] = n
    if past_due_quizzes:
        for sid, n in (
            db.query(QuizSubmission.student_id, func.count(QuizSubmission.id))
            .filter(QuizSubmission.quiz_id.in_(past_due_quizzes))
            .group_by(QuizSubmission.student_id)
            .all()
        ):
            submitted_quizzes[sid] = n
    last_seen = dict(
        db.query(AuditLog.user_id, func.max(AuditLog.created_at))
        .filter(AuditLog.user_id.in_(_empty_if_none(list(students))))
        .group_by(AuditLog.user_id)
        .all()
    )
    cutoff = now - timedelta(days=INACTIVE_DAYS)
    out: List[S.AtRiskStudent] = []
    for sid, user in students.items():
        reasons: List[S.RiskReason] = []
        avg = student_avg.get(sid)
        graded_n = len(per_student.get(sid, []))
        if avg is not None and graded_n >= 2 and avg < LOW_AVERAGE_PCT:
            reasons.append(S.RiskReason(code="LOW_AVERAGE", detail=f"Average {avg:.0f}% across {graded_n} graded items"))
        missing = max(0, due_so_far - submitted_assignments.get(sid, 0) - submitted_quizzes.get(sid, 0))
        if missing >= 2:
            reasons.append(S.RiskReason(code="MISSING_WORK", detail=f"Has not submitted {missing} of {due_so_far} items that are past due"))
        seen = aware(last_seen.get(sid))
        if seen is None:
            reasons.append(S.RiskReason(code="INACTIVE", detail="No activity recorded yet"))
        elif seen < cutoff:
            reasons.append(S.RiskReason(code="INACTIVE", detail=f"No activity for {(now - seen).days} days"))
        if reasons:
            out.append(
                S.AtRiskStudent(
                    student_id=sid, name=display_name(user), email=user.email,
                    average_pct=round(avg, 1) if avg is not None else None, missing_items=missing,
                    last_active=seen, reasons=reasons,
                )
            )
    out.sort(key=lambda s: (-len(s.reasons), s.average_pct if s.average_pct is not None else 101.0, s.name))
    return out[:15]


def _engagement(db: Session, course_id: int, student_ids: List[int], rng: S.RangeInfo) -> List[S.EngagementPoint]:
    start, end = rng.start, rng.end
    active: Dict[date, set] = defaultdict(set)
    for day_raw, uid in (
        db.query(func.date(AuditLog.created_at), AuditLog.user_id)
        .filter(
            AuditLog.created_at >= start,
            AuditLog.course_id == course_id,
            AuditLog.user_id.in_(student_ids),
        )
        .distinct()
        .all()
    ):
        active[to_date(day_raw)].add(uid)
    tutor = {
        to_date(d): n
        for d, n in db.query(func.date(ChatMessage.created_at), func.count(ChatMessage.id))
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .filter(
            ChatSession.course_id == course_id, ChatSession.user_id.in_(student_ids),
            ChatMessage.role == "user", ChatMessage.created_at >= start,
        )
        .group_by(func.date(ChatMessage.created_at))
        .all()
    }
    subs: Dict[date, int] = defaultdict(int)
    for d, n in (
        db.query(func.date(AssignmentSubmission.submission_time), func.count(AssignmentSubmission.id))
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(Assignment.course_id == course_id, Assignment.status != DRAFT, AssignmentSubmission.submission_time >= start)
        .group_by(func.date(AssignmentSubmission.submission_time))
        .all()
    ):
        subs[to_date(d)] += n
    for d, n in (
        db.query(func.date(QuizSubmission.submission_time), func.count(QuizSubmission.id))
        .join(Quiz, Quiz.id == QuizSubmission.quiz_id)
        .filter(Quiz.course_id == course_id, Quiz.status != DRAFT, QuizSubmission.submission_time >= start)
        .group_by(func.date(QuizSubmission.submission_time))
        .all()
    ):
        subs[to_date(d)] += n
    return [
        S.EngagementPoint(date=d, active_students=len(active.get(d, ())), tutor_questions=tutor.get(d, 0), submissions=subs.get(d, 0))
        for d in _day_range(start, end)
    ]


def _normalise_question(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower()).rstrip("?.! ")


def _tutor_usage(db: Session, course_id: int, student_ids: List[int], start: datetime) -> S.TutorUsage:
    """How students use the course tutor. Questions are reported without who asked them."""
    rows = (
        db.query(ChatMessage.session_id, ChatMessage.id, ChatMessage.role, ChatMessage.content, ChatMessage.sources)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .filter(
            ChatSession.course_id == course_id, ChatSession.user_id.in_(student_ids),
            ChatMessage.created_at >= start,
        )
        .order_by(ChatMessage.session_id, ChatMessage.id)
        .limit(5000)
        .all()
    )
    asked = answered = without = 0
    last_question: Dict[int, str] = {}
    unanswered: Counter = Counter()
    display: Dict[str, str] = {}
    for session_id, _mid, role, content, sources in rows:
        if role == "user":
            asked += 1
            last_question[session_id] = content or ""
        elif role == "assistant":
            has_sources = False
            if sources:
                try:
                    has_sources = bool(json.loads(sources))
                except (TypeError, ValueError):
                    has_sources = False
            if has_sources:
                answered += 1
            else:
                without += 1
                q = last_question.get(session_id)
                if q:
                    key = _normalise_question(q)
                    if key:
                        unanswered[key] += 1
                        display.setdefault(key, q.strip()[:140])
    top = [S.UnansweredQuestion(question=display[k], times_asked=n) for k, n in unanswered.most_common(8)]
    total_answers = answered + without
    return S.TutorUsage(
        questions_asked=asked, answered_from_material=answered, without_material_sources=without,
        answered_from_material_pct=pct(answered, total_answers) if total_answers else None, top_unanswered=top,
    )


# ═════════════════════════════════════════════════════════════════════════════
# Student
# ═════════════════════════════════════════════════════════════════════════════

def student_insights(db: Session, student: User) -> S.StudentInsights:
    now = now_utc()
    course_rows = (
        db.query(Course, User)
        .join(RegisteredCourse, RegisteredCourse.course_id == Course.id)
        .join(User, User.id == Course.instructor_id)
        .filter(RegisteredCourse.user_id == student.id)
        .all()
    )
    courses = {c.id: (c, t) for c, t in course_rows}
    course_ids = _empty_if_none(list(courses))

    assignments = db.query(Assignment).filter(Assignment.course_id.in_(course_ids), Assignment.status != DRAFT).all()
    quizzes = db.query(Quiz).filter(Quiz.course_id.in_(course_ids), Quiz.status != DRAFT).all()
    a_by_id = {a.id: a for a in assignments}
    q_by_id = {q.id: q for q in quizzes}
    my_a = {
        s.assignment_id: s
        for s in db.query(AssignmentSubmission).filter(
            AssignmentSubmission.student_id == student.id, AssignmentSubmission.assignment_id.in_(_empty_if_none(list(a_by_id)))
        )
    }
    my_q = {
        s.quiz_id: s
        for s in db.query(QuizSubmission).filter(
            QuizSubmission.student_id == student.id, QuizSubmission.quiz_id.in_(_empty_if_none(list(q_by_id)))
        )
    }

    # anonymous course averages (per-student mean, then mean of students), only with enough peers
    peer_scores: Dict[int, Dict[int, List[float]]] = defaultdict(lambda: defaultdict(list))
    for course_id, sid, grade, total in (
        db.query(Assignment.course_id, AssignmentSubmission.student_id, AssignmentSubmission.grade, Assignment.total_marks)
        .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
        .filter(Assignment.course_id.in_(course_ids), Assignment.status != DRAFT, AssignmentSubmission.grade.isnot(None))
        .all()
    ):
        if total:
            peer_scores[course_id][sid].append(float(grade) / float(total) * 100.0)
    for course_id, sid, score, total in (
        db.query(Quiz.course_id, QuizSubmission.student_id, QuizSubmission.total_score, Quiz.total_marks)
        .join(Quiz, Quiz.id == QuizSubmission.quiz_id)
        .filter(Quiz.course_id.in_(course_ids), Quiz.status != DRAFT, QuizSubmission.total_score.isnot(None))
        .all()
    ):
        if total:
            peer_scores[course_id][sid].append(float(score) / float(total) * 100.0)

    trend: List[S.TrendPoint] = []
    course_progress: List[S.StudentCourseProgress] = []
    all_pcts: List[float] = []
    attention: List[S.AttentionItem] = []
    upcoming: List[S.UpcomingItem] = []
    overdue_total = 0

    for course_id, (course, teacher) in courses.items():
        items_a = [a for a in assignments if a.course_id == course_id]
        items_q = [q for q in quizzes if q.course_id == course_id]
        scores: List[float] = []
        submitted = 0
        due_so_far = 0
        for a in items_a:
            sub = my_a.get(a.id)
            deadline = aware(a.deadline)
            if deadline <= now:
                due_so_far += 1
            if sub:
                submitted += 1
                if sub.grade is not None and a.total_marks:
                    score = float(sub.grade) / float(a.total_marks) * 100.0
                    scores.append(score)
                    trend.append(S.TrendPoint(date=aware(sub.submission_time), course_id=course_id, course=course.name, title=a.title, type="assignment", score_pct=round(score, 1)))
                    if score < LOW_AVERAGE_PCT:
                        attention.append(S.AttentionItem(kind="assignment", reason="low_score", id=a.id, course_id=course_id, course=course.name, title=a.title, detail=f"You scored {score:.0f}%", when=aware(sub.graded_at or sub.submission_time)))
            else:
                if deadline > now:
                    upcoming.append(S.UpcomingItem(kind="assignment", id=a.id, course_id=course_id, course=course.name, title=a.title, deadline=deadline, days_left=round((deadline - now).total_seconds() / 86400.0, 1)))
                else:
                    overdue_total += 1
                    attention.append(S.AttentionItem(kind="assignment", reason="overdue", id=a.id, course_id=course_id, course=course.name, title=a.title, detail=f"Was due {deadline:%d %b}; not submitted yet", when=deadline))
        for q in items_q:
            sub = my_q.get(q.id)
            deadline = aware(q.deadline)
            if deadline <= now:
                due_so_far += 1
            if sub:
                submitted += 1
                if sub.total_score is not None and q.total_marks:
                    score = float(sub.total_score) / float(q.total_marks) * 100.0
                    scores.append(score)
                    trend.append(S.TrendPoint(date=aware(sub.submission_time), course_id=course_id, course=course.name, title=q.title, type="quiz", score_pct=round(score, 1)))
                    if score < LOW_AVERAGE_PCT:
                        attention.append(S.AttentionItem(kind="quiz", reason="low_score", id=q.id, course_id=course_id, course=course.name, title=q.title, detail=f"You scored {score:.0f}%", when=aware(sub.submission_time)))
            else:
                if deadline > now:
                    upcoming.append(S.UpcomingItem(kind="quiz", id=q.id, course_id=course_id, course=course.name, title=q.title, deadline=deadline, days_left=round((deadline - now).total_seconds() / 86400.0, 1)))
                else:
                    overdue_total += 1
                    attention.append(S.AttentionItem(kind="quiz", reason="overdue", id=q.id, course_id=course_id, course=course.name, title=q.title, detail=f"Was due {deadline:%d %b}; not attempted", when=deadline))
        my_avg = round(sum(scores) / len(scores), 1) if scores else None
        all_pcts.extend(scores)

        peers = [sum(v) / len(v) for v in peer_scores.get(course_id, {}).values() if v]
        course_avg = round(sum(peers) / len(peers), 1) if len(peers) >= MIN_PEERS_FOR_AVERAGE else None
        standing = None
        if my_avg is not None and course_avg is not None:
            standing = "above" if my_avg >= course_avg + 5 else "below" if my_avg <= course_avg - 5 else "near"
        course_progress.append(
            S.StudentCourseProgress(
                course_id=course_id, name=course.name, teacher_name=display_name(teacher), graded_items=len(scores),
                submitted=submitted, due_so_far=due_so_far, total_items=len(items_a) + len(items_q),
                average_pct=my_avg, course_average_pct=course_avg, standing=standing,
            )
        )

    trend.sort(key=lambda t: t.date)
    upcoming.sort(key=lambda u: u.deadline)
    attention.sort(key=lambda a: a.when or now, reverse=True)
    summary = S.StudentSummary(
        overall_average_pct=round(sum(all_pcts) / len(all_pcts), 1) if all_pcts else None,
        graded=len(all_pcts),
        submitted=len(my_a) + len(my_q),
        overdue=overdue_total,
        courses=len(courses),
    )
    course_progress.sort(key=lambda c: c.name)
    return S.StudentInsights(
        generated_at=now, summary=summary, courses=course_progress, trend=trend[-60:],
        upcoming=upcoming[:10], needs_attention=attention[:10],
    )
