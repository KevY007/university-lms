"""Demo data: three fictional institutions with weeks of believable activity.

    uv run python -m app.seeders.demo                 # create all three (skips ones that exist)
    uv run python -m app.seeders.demo --reset         # delete and recreate them
    uv run python -m app.seeders.demo --only riverside,beacon
    uv run python -m app.seeders.demo --no-index      # skip building the tutor's PDF indexes (faster)
    uv run python -m app.seeders.demo --force         # allow running when ENVIRONMENT=production

Everything is written through the normal tenant machinery: each institution is created as its own
tenant, all structural rows go through a session scoped to that tenant (so ``institution_id`` is
stamped by ``app/core/tenancy.py``), and bulk event rows (audit log, AI usage, chat, quiz answers) are
inserted with the institution id set explicitly. Generation is deterministic for a given ``--seed``
(timestamps are relative to "now", so they always look recent). All demo users share the password
``DemoPass123!``. The platform admin account is never touched.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import sys
import tempfile
import zlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from passlib.context import CryptContext
from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.core.tenancy import tenant_session, unscoped
from app.seeders import demo_content as content
from app.seeders.demo_names import check_not_forbidden, generate_people
from app.utils.constant.globals import UserRole
from app.utils.simple_pdf import build_pdf

logger = logging.getLogger("demo-seed")

DEMO_PASSWORD = "DemoPass123!"
_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri"]
TIME_SLOTS = ["08:30-10:00", "10:15-11:45", "12:30-14:00", "14:15-15:45", "16:00-17:30"]
DAY_PATTERNS = [("Mon", "Wed"), ("Tue", "Thu"), ("Mon", "Thu"), ("Wed", "Fri"), ("Tue", "Fri"), ("Mon", "Fri")]
MODEL_NAMES = ["gemini:gemini-3.5-flash", "groq:qwen/qwen3.8-27b", "groq:openai/gpt-oss-120b", "gemini:gemini-3.5-flash-lite"]


# ── specs ─────────────────────────────────────────────────────────────────────

@dataclass
class CourseSpec:
    name: str
    subject: str
    group: str
    typed_plagiarism: bool = False
    meeting_url: Optional[str] = None


@dataclass
class InstSpec:
    slug: str
    name: str
    domain: str
    timezone: str
    contact_email: str
    n_teachers: int
    n_students: int
    courses: List[CourseSpec]
    groups: List[str]
    rooms: List[Tuple[str, str, int, str]]
    plan: str = "free"
    ai_daily_quota: Optional[int] = None
    max_users: Optional[int] = None
    registration_open: bool = True
    tagline: str = ""
    addons: Tuple[str, ...] = ()  # platform-enabled add-ons (see app/core/addons.py)


RIVERSIDE = InstSpec(
    slug="riverside", name="Riverside Academy", domain="riverside.demo", timezone="Asia/Karachi", contact_email="office@riverside.demo",
    n_teachers=8, n_students=58, groups=["matric", "inter"], registration_open=True, tagline="Private school: Matric and Intermediate",
    addons=("handwriting_verification",),
    courses=[
        CourseSpec("Matric Physics", "physics", "matric"), CourseSpec("Matric Chemistry", "chemistry", "matric"),
        CourseSpec("Matric Biology", "biology", "matric"), CourseSpec("Matric Mathematics", "mathematics", "matric"),
        CourseSpec("Matric English", "english", "matric", typed_plagiarism=True),
        CourseSpec("Intermediate Physics", "physics", "inter"), CourseSpec("Intermediate Chemistry", "chemistry", "inter"),
        CourseSpec("Intermediate Mathematics", "mathematics", "inter"),
        CourseSpec("Intermediate Computer Science", "computer_science", "inter"),
        CourseSpec("Intermediate Economics", "economics", "inter", typed_plagiarism=True),
    ],
    rooms=[("R-101", "Main Block", 40, "classroom"), ("R-102", "Main Block", 40, "classroom"), ("R-201", "Main Block", 36, "classroom"),
           ("Physics Lab", "Science Wing", 30, "lab"), ("Chemistry Lab", "Science Wing", 30, "lab"), ("Computer Lab", "Science Wing", 32, "lab"),
           ("Hall A", "Main Block", 120, "auditorium")],
)

BEACON = InstSpec(
    slug="beacon", name="Beacon Tuition Centre", domain="beacon.demo", timezone="Asia/Dubai", contact_email="hello@beacon.demo",
    n_teachers=6, n_students=44, groups=["olevel", "alevel"], registration_open=False, plan="standard", ai_daily_quota=120,
    tagline="Tuition academy: O and A Levels",
    courses=[
        CourseSpec("O Level Chemistry", "chemistry", "olevel", meeting_url="https://meet.jit.si/beacon-o-level-chemistry"),
        CourseSpec("O Level Physics", "physics", "olevel", meeting_url="https://meet.jit.si/beacon-o-level-physics"),
        CourseSpec("O Level Mathematics", "mathematics", "olevel"), CourseSpec("O Level English Language", "english", "olevel", typed_plagiarism=True),
        CourseSpec("A Level Mathematics", "mathematics", "alevel", meeting_url="https://meet.jit.si/beacon-a-level-maths"),
        CourseSpec("A Level Physics", "physics", "alevel"), CourseSpec("A Level Biology", "biology", "alevel"),
        CourseSpec("A Level Economics", "economics", "alevel", typed_plagiarism=True),
    ],
    rooms=[("Room 1", "Beacon House", 24, "classroom"), ("Room 2", "Beacon House", 24, "classroom"), ("Room 3", "Beacon House", 18, "classroom"),
           ("Science Room", "Beacon House", 20, "lab")],
)

QUILL = InstSpec(
    slug="quill", name="Quill & Compass Tutors", domain="quill.demo", timezone="Europe/London", contact_email="studio@quill.demo",
    n_teachers=3, n_students=24, groups=["studio"], registration_open=True, plan="free", ai_daily_quota=80, max_users=60,
    tagline="Independent tutor studio",
    courses=[
        CourseSpec("Writing Studio", "english", "studio", typed_plagiarism=True, meeting_url="https://meet.jit.si/quill-writing-studio"),
        CourseSpec("Mathematics Foundations", "mathematics", "studio"),
        CourseSpec("Computer Science Starter", "computer_science", "studio", meeting_url="https://meet.jit.si/quill-cs-starter"),
        CourseSpec("Science Skills", "physics", "studio"),
    ],
    rooms=[("Studio", "Quill House", 12, "classroom"), ("Workshop", "Quill House", 8, "classroom")],
)

ALL_SPECS: Dict[str, InstSpec] = {s.slug: s for s in (RIVERSIDE, BEACON, QUILL)}


def shrink(spec: InstSpec, *, teachers: int, students: int, courses: int, groups: Optional[Sequence[str]] = None) -> InstSpec:
    """A smaller copy of a spec (used by the tests to keep the suite fast)."""
    keep_groups = list(groups) if groups else spec.groups[:1]
    chosen = [c for c in spec.courses if c.group in keep_groups][:courses]
    return replace(spec, n_teachers=teachers, n_students=students, courses=chosen, groups=keep_groups)


# ── small helpers ─────────────────────────────────────────────────────────────

def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _monday(dt: datetime) -> datetime:
    return (dt - timedelta(days=dt.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _current_term(now: datetime) -> Tuple[str, int]:
    if now.month == 1:
        return "Fall", now.year - 1
    if now.month >= 9:
        return "Fall", now.year
    if now.month <= 5:
        return "Spring", now.year
    return "Summer", now.year


def _role_label(role: UserRole) -> str:
    return f"UserRole.{role.name}"


def _score_feedback(rng: random.Random, pct: float) -> str:
    for floor, options in content.FEEDBACK_BY_SCORE:
        if pct >= floor:
            return rng.choice(options)
    return ""


def _bulk(db: Session, model, rows: List[dict], chunk: int = 2000) -> None:
    """Insert many rows with plain Core statements on the session's connection. The caller sets
    ``institution_id`` on every row, so these bypass the ORM stamp but never the tenant."""
    table = model.__table__ if hasattr(model, "__table__") else model
    conn = db.connection()
    for i in range(0, len(rows), chunk):
        conn.execute(insert(table), rows[i : i + chunk])


@dataclass
class _Person:
    id: int
    first: str
    last: str
    email: str
    role: UserRole
    ability: float = 70.0
    reliability: float = 0.9
    engagement: float = 0.7
    group: str = ""
    courses: List[int] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"


# ── main entry ────────────────────────────────────────────────────────────────

def seed_institution(
    spec: InstSpec,
    *,
    seed: int = 2026,
    index_pdfs: bool = True,
    write_files: bool = True,
    weeks: int = 10,
    session_factory=None,
) -> dict:
    """Create one institution with all its demo data. Returns a summary dict (counts + logins).

    The institution must not exist yet (the CLI handles skip/reset)."""
    from app.api.functions import institution as inst_fn
    from app.core import database
    from app.core.storage import LocalStorageProvider, get_storage, tenant_key
    from app.models.announcement import Announcement
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.audit_log import AuditLog
    from app.models.chat import ChatMessage, ChatSession
    from app.models.chatroom import ChatRoomMessage, ChatRoomPoll, ChatRoomPollVote
    from app.models.course import Course, CourseSchedule
    from app.models.course_objective import CourseObjective, assignment_clos, quiz_clos
    from app.models.course_upload import CourseUpload
    from app.models.institution import AiUsage, Institution
    from app.models.lecture_feedback import LectureFeedback
    from app.models.plagiarism import PlagiarismCheck
    from app.models.quiz import Quiz, QuizOption, QuizQuestion, QuizSubmission, QuizSubmissionAnswer
    from app.models.registered_course import RegisteredCourse
    from app.models.room import Room
    from app.models.semester_config import SemesterConfig
    from app.models.teacher_review import ReviewDispute, TeacherReview
    from app.models.user import User
    from app.models.weekly_feedback import WeeklyCourseFeedback
    from app.models.weekly_roadmap import WeeklyRoadmap

    rng = random.Random(seed + zlib.crc32(spec.slug.encode()))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    term_start = _monday(now - timedelta(weeks=weeks))
    semester, year = _current_term(now)
    password_hash = _pwd.hash(DEMO_PASSWORD)
    storage = get_storage()
    local_storage = isinstance(storage, LocalStorageProvider)
    session_factory = session_factory or database.SessionLocal

    # 1. the institution and its admin (platform-level, unscoped)
    boot = session_factory()
    with unscoped(boot):
        inst = inst_fn.create_institution(
            boot, name=spec.name, slug=spec.slug, contact_email=spec.contact_email, timezone_name=spec.timezone,
            plan=spec.plan, max_users=spec.max_users, ai_daily_quota=spec.ai_daily_quota, addons=list(spec.addons),
        )
        boot.commit()
        institution_id = inst.id
    boot.close()

    db = session_factory()
    from app.core.tenancy import set_tenant

    set_tenant(db, institution_id)               # every ORM row below is stamped with this institution

    taken: set = set()
    people: List[_Person] = []

    def add_user(first: str, last: str, email: str, role: UserRole, **extra) -> _Person:
        check_not_forbidden(first, last, email)
        u = User(email=email, password=password_hash, first_name=first, last_name=last, role=role, is_active=True,
                 must_change_password=False, password_changed_at=now - timedelta(days=weeks * 7), **extra)
        db.add(u)
        db.flush()
        p = _Person(id=u.id, first=first, last=last, email=email, role=role)
        people.append(p)
        return p

    admin_first, admin_last = ("Ayesha", "Raza") if spec.slug == "riverside" else (("Hamid", "Farooq") if spec.slug == "beacon" else ("Imogen", "Hart"))
    taken.add(f"admin@{spec.domain}")
    admin = add_user(admin_first, admin_last, f"admin@{spec.domain}", UserRole.ADMIN)
    teachers = [add_user(f, l, e, UserRole.FACULTY) for f, l, e in generate_people(rng, spec.n_teachers, spec.domain, taken)]
    students = [add_user(f, l, e, UserRole.STUDENT) for f, l, e in generate_people(rng, spec.n_students, spec.domain, taken)]
    for s in students:
        s.ability = _clamp(rng.gauss(68, 14), 28, 97)
        s.reliability = _clamp(rng.gauss(0.88, 0.1), 0.4, 1.0)
        s.engagement = _clamp(rng.gauss(0.7, 0.25), 0.08, 1.0)
        s.group = spec.groups[rng.randrange(len(spec.groups))] if len(spec.groups) > 1 else spec.groups[0]
    for t in teachers:
        t.engagement = _clamp(rng.gauss(0.85, 0.08), 0.5, 1.0)
    admin.engagement = 0.9

    # 2. semester config, rooms
    db.add(SemesterConfig(current_semester=semester, current_year=year, is_self_registration_open=spec.registration_open))
    rooms = []
    for name, building, capacity, rtype in spec.rooms:
        r = Room(name=name, building=building, capacity=capacity, room_type=rtype, is_active=True)
        db.add(r)
        rooms.append(r)
    db.flush()

    # 3. courses with clash-free schedules
    used_room: set = set()
    used_teacher: set = set()
    used_group: Dict[str, set] = {g: set() for g in spec.groups}
    course_rows: List[dict] = []
    for i, cs in enumerate(spec.courses):
        teacher = teachers[i % len(teachers)]
        placed = None
        for slot in rng.sample(TIME_SLOTS, len(TIME_SLOTS)):
            for pattern in rng.sample(DAY_PATTERNS, len(DAY_PATTERNS)):
                keys = [(d, slot) for d in pattern]
                if any(k in used_group[cs.group] or (teacher.id, k) in used_teacher for k in keys):
                    continue
                preferred = [r for r in rooms if (("Lab" in r.name or r.room_type == "lab") == (cs.subject in ("chemistry", "physics", "computer_science")))] or rooms
                for room in preferred + [r for r in rooms if r not in preferred]:
                    if all((room.id, k) not in used_room for k in keys):
                        placed = (pattern, slot, room)
                        break
                if placed:
                    break
            if placed:
                break
        if not placed:
            raise RuntimeError(f"Could not place {cs.name} in the timetable; use fewer courses or more rooms")
        pattern, slot, room = placed
        for d in pattern:
            used_group[cs.group].add((d, slot))
            used_teacher.add((teacher.id, (d, slot)))
            used_room.add((room.id, (d, slot)))
        c = Course(name=cs.name, instructor_id=teacher.id, semester=semester, year=year, max_seats=40, meeting_url=cs.meeting_url,
                   room_number=room.name, schedule_days=json.dumps(list(pattern)), schedule_time=slot,
                   created_at=term_start - timedelta(days=14), prerequisite_names=None)
        db.add(c)
        db.flush()
        for d in pattern:
            db.add(CourseSchedule(course_id=c.id, day=d, schedule_time=slot, room_id=room.id, room_number=room.name))
        course_rows.append({"spec": cs, "course": c, "teacher": teacher, "room": room, "students": [], "uploads": [], "assignments": [], "quizzes": []})

    # 4. enrolments (each student takes the courses of their group, dropping at most one)
    for row in course_rows:
        cs = row["spec"]
        pool = [s for s in students if s.group == cs.group]
        row["pool"] = pool
    by_group: Dict[str, List[dict]] = {}
    for row in course_rows:
        by_group.setdefault(row["spec"].group, []).append(row)
    enrol_rows = []
    for s in students:
        mine = list(by_group.get(s.group, []))
        if len(mine) > 3 and rng.random() < 0.5:
            mine.pop(rng.randrange(len(mine)))
        for row in mine:
            joined = term_start + timedelta(days=rng.choice([0, 0, 0, 1, 2, 3, 5, 9, 16]), hours=rng.randrange(8, 18))
            db.add(RegisteredCourse(user_id=s.id, course_id=row["course"].id, created_at=joined))
            row["students"].append(s)
            s.courses.append(row["course"].id)
    for row in course_rows:
        # a "full" course now and then, and varied fill levels
        enrolled = len(row["students"])
        row["course"].max_seats = enrolled if (enrolled and rng.random() < 0.12) else max(enrolled + rng.randint(2, 12), 12)
        if row["students"]:
            row["at_risk"] = rng.choice(row["students"]).id
        else:
            row["at_risk"] = None
    db.flush()

    # 5. course materials (real PDFs), roadmap, CLOs, announcements
    ext_dir = Path(tempfile.mkdtemp(prefix="unilms-demo-"))
    indexed = 0
    for row in course_rows:
        cs, course, teacher = row["spec"], row["course"], row["teacher"]
        subject = content.SUBJECTS[cs.subject]
        for d, doc in enumerate(subject["docs"]):
            filename = f"{doc['title']}.pdf"
            uploaded_at = term_start + timedelta(days=2 + d * 21, hours=10)
            up = CourseUpload(course_id=course.id, uploader_id=teacher.id, name=filename, location="pending", is_course_material=True,
                              upload_time=uploaded_at, created_at=uploaded_at, material_date=uploaded_at)
            db.add(up)
            db.flush()
            data = build_pdf(f"{doc['title']}", doc["sections"], footer=f"{cs.name}  |  {spec.name}")
            key = tenant_key(institution_id, f"course_uploads/{course.id}/{up.id}.pdf")
            if local_storage:
                key = "data/" + key
            if write_files or index_pdfs:
                tmp = ext_dir / f"{up.id}.pdf"
                tmp.write_bytes(data)
                up.location = storage.save_path(tmp, key, "application/pdf")
            else:
                up.location = key
            row["uploads"].append(up)
        row["subject"] = subject
        for w, topic in enumerate(subject["roadmap"], start=1):
            db.add(WeeklyRoadmap(course_id=course.id, week_number=w, topic=topic, objectives=f"Understand and apply: {topic.lower()}.",
                                 notes="Quiz or short task at the end of the week" if w % 3 == 0 else None, is_completed=w <= weeks - 1))
        clo_ids = []
        for n, text in enumerate(subject["clos"], start=1):
            clo = CourseObjective(course_id=course.id, code=f"CLO-{n}", description=text, weight=1)
            db.add(clo)
            clo_ids.append(clo)
        row["clos"] = clo_ids
        for k, (title, body) in enumerate(rng.sample(content.ANNOUNCEMENT_TEMPLATES, 4)):
            db.add(Announcement(course_id=course.id, author_id=teacher.id, title=title, body=body,
                                created_at=now - timedelta(days=rng.randint(1, weeks * 7 - 2), hours=rng.randrange(0, 12)) if k else now - timedelta(hours=rng.randint(2, 30))))
    db.flush()
    if index_pdfs:
        from app.utils.embedding_store import build_and_save

        for row in course_rows:
            for up in row["uploads"]:
                resolved = storage.resolve(up.location)
                if resolved and Path(resolved).exists() and build_and_save(up.id, str(resolved), up.name):
                    indexed += 1

    # 6. assignments, submissions, plagiarism flags
    submissions_total = graded_total = 0
    for row in course_rows:
        cs, course, teacher, subject = row["spec"], row["course"], row["teacher"], row["subject"]
        slow_teacher = (teacher.id % 3 == 0)
        deadlines = [term_start + timedelta(weeks=w, days=4, hours=17) for w in (2, 5, 8)]
        blueprint = [(content_title, desc) for content_title, desc in subject["assignments"]]
        titles = [f"{cs.name}: {blueprint[0][0]}", f"{cs.name}: {blueprint[1][0]}", f"{cs.name}: Unit review task"]
        descs = [blueprint[0][1], blueprint[1][1], "Complete the unit review questions and submit your answers as a single document."]
        for idx, deadline in enumerate(deadlines):
            total = rng.choice([20, 25, 30, 50]) if idx else rng.choice([20, 30])
            a = Assignment(course_id=course.id, created_by_id=teacher.id, title=titles[idx], description=descs[idx], deadline=deadline,
                           total_marks=total, lock_after_deadline=True, requires_typed_plagiarism=(cs.typed_plagiarism and idx < 2),
                           difficulty=rng.choice(["Easy", "Medium", "Medium", "Hard"]), status="published", created_at=deadline - timedelta(days=11))
            db.add(a)
            row["assignments"].append(a)
        upcoming = Assignment(course_id=course.id, created_by_id=teacher.id, title=f"{cs.name}: Weekly practice set", description="Short practice questions on this week's topic.",
                              deadline=now + timedelta(days=rng.randint(3, 8), hours=2), total_marks=20, status="published", created_at=now - timedelta(days=3))
        db.add(upcoming)
        row["assignments"].append(upcoming)
        if rng.random() < 0.55:
            db.add(Assignment(course_id=course.id, created_by_id=teacher.id, title=f"{cs.name}: AI-drafted revision task (draft)",
                              description="Drafted with the AI assistant. Review before publishing.", deadline=now + timedelta(days=14), total_marks=15,
                              status="draft", created_at=now - timedelta(hours=rng.randint(1, 20))))
        db.flush()
        for ci, clo in enumerate(row["clos"][:2]):
            _bulk(db, assignment_clos, [{"assignment_id": row["assignments"][ci].id, "clo_id": clo.id, "institution_id": institution_id}])

        # shared submission pool and a couple of copy pairs for typed assignments
        for ai, a in enumerate(row["assignments"][:3]):
            subs_for_plag: List[AssignmentSubmission] = []
            for s in row["students"]:
                reliability = 0.35 if s.id == row["at_risk"] else s.reliability
                if rng.random() > reliability:
                    continue
                late = rng.random() < 0.1
                submitted = a.deadline - timedelta(hours=rng.randint(2, 70)) + (timedelta(hours=rng.randint(3, 30)) if late else timedelta())
                ability = s.ability - (22 if s.id == row["at_risk"] else 0)
                pct = _clamp(ability + rng.gauss(0, 9) - (4 if ai == 1 else 0), 12, 100)
                grade = round(pct / 100 * float(a.total_marks) * 2) / 2
                graded_prob = 1.0 if ai < 2 else (0.35 if slow_teacher else 0.7)
                graded = rng.random() < graded_prob
                graded_at = submitted + timedelta(days=rng.randint(1, 3 if not slow_teacher else 7), hours=rng.randint(0, 20)) if graded else None
                if graded_at and graded_at > now:
                    graded, graded_at = False, None
                up = CourseUpload(course_id=course.id, uploader_id=s.id, name=f"{cs.name.replace(' ', '-').lower()}-{a.id}-{s.last.lower()}.txt",
                                  location="pending", is_course_material=False, upload_time=submitted, created_at=submitted)
                db.add(up)
                db.flush()
                if write_files:
                    sample = row["subject"]["docs"][0]["sections"][0][1][0]
                    tmp = ext_dir / f"s{up.id}.txt"
                    tmp.write_text(f"{s.name}\n{a.title}\n\n{sample}\n", encoding="utf-8")
                    key = tenant_key(institution_id, f"course_uploads/{course.id}/{up.id}.txt")
                    up.location = storage.save_path(tmp, ("data/" + key) if local_storage else key, "text/plain")
                else:
                    up.location = tenant_key(institution_id, f"course_uploads/{course.id}/{up.id}.txt")
                sub = AssignmentSubmission(assignment_id=a.id, student_id=s.id, upload_id=up.id, submission_time=submitted,
                                           grade=grade if graded else None, graded_by_id=teacher.id if graded else None, graded_at=graded_at,
                                           feedback=_score_feedback(rng, pct) if graded else None, ocr_status="completed" if a.requires_typed_plagiarism else "pending",
                                           forensic_analysis_completed=bool(a.requires_typed_plagiarism), forensic_progress=100 if a.requires_typed_plagiarism else 0,
                                           created_at=submitted)
                db.add(sub)
                submissions_total += 1
                graded_total += 1 if graded else 0
                subs_for_plag.append(sub)
            db.flush()
            if a.requires_typed_plagiarism and subs_for_plag:
                copy_pairs = set()
                if len(subs_for_plag) >= 4 and ai == 1:
                    first, second = rng.sample(subs_for_plag, 2)
                    copy_pairs = {first.id, second.id}
                    sims = {first.id: (second.id, rng.uniform(86, 95)), second.id: (first.id, rng.uniform(86, 95))}
                rows_p = []
                for sub in subs_for_plag:
                    if sub.id in copy_pairs:
                        partner, sim = sims[sub.id]
                        rows_p.append({"submission_id": sub.id, "check_type": "tfidf", "similarity_score": round(sim, 2), "flagged": True,
                                       "matched_submission_ids": json.dumps([partner]), "matched_snippets": None, "institution_id": institution_id,
                                       "created_at": sub.submission_time + timedelta(minutes=3)})
                    else:
                        rows_p.append({"submission_id": sub.id, "check_type": "tfidf", "similarity_score": round(rng.betavariate(2, 7) * 55, 2),
                                       "flagged": False, "matched_submission_ids": None, "matched_snippets": None, "institution_id": institution_id,
                                       "created_at": sub.submission_time + timedelta(minutes=3)})
                _bulk(db, PlagiarismCheck, rows_p)

    # 7. quizzes and attempts
    quiz_attempts = 0
    for row in course_rows:
        cs, course, teacher, subject = row["spec"], row["course"], row["teacher"], row["subject"]
        bank = list(subject["questions"])
        plan = [(term_start + timedelta(weeks=3, days=2, hours=18), "published"), (term_start + timedelta(weeks=7, days=2, hours=18), "published"),
                (now + timedelta(days=rng.randint(3, 6), hours=20), "published")]
        for qi, (deadline, status) in enumerate(plan):
            picks = rng.sample(bank, k=min(6, len(bank)))
            q = Quiz(course_id=course.id, created_by_id=teacher.id, title=f"{cs.name}: Quiz {qi + 1}", description="Short multiple-choice quiz.",
                     deadline=deadline, total_marks=len(picks), time_limit_minutes=15, difficulty=rng.choice(["Easy", "Medium"]), status=status,
                     created_at=deadline - timedelta(days=9) if deadline < now else now - timedelta(days=2))
            db.add(q)
            db.flush()
            questions = []
            for order, (text, options, correct) in enumerate(picks):
                qq = QuizQuestion(quiz_id=q.id, question_text=text, marks=1, order=order)
                db.add(qq)
                db.flush()
                opts = []
                for oi, opt in enumerate(options):
                    o = QuizOption(question_id=qq.id, option_text=opt, is_correct=(oi == correct), order=oi)
                    db.add(o)
                    opts.append(o)
                db.flush()
                questions.append((qq, opts, correct))
            row["quizzes"].append((q, questions))
            if row["clos"]:
                _bulk(db, quiz_clos, [{"quiz_id": q.id, "clo_id": row["clos"][qi % len(row["clos"])].id, "institution_id": institution_id}])
            if deadline > now:
                continue
            answers = []
            for s in row["students"]:
                if rng.random() > 0.9 * (0.5 + s.reliability / 2) or (s.id == row["at_risk"] and rng.random() < 0.6):
                    continue
                at = deadline - timedelta(days=rng.randint(0, 3), hours=rng.randint(1, 20))
                ability = s.ability - (20 if s.id == row["at_risk"] else 0)
                sub = QuizSubmission(quiz_id=q.id, student_id=s.id, submission_time=at, time_taken_minutes=rng.randint(6, 15), created_at=at)
                db.add(sub)
                db.flush()
                score = 0
                for qn, (qq, opts, correct) in enumerate(questions):
                    p = _clamp(ability / 100 + 0.12 - 0.05 * qn + rng.gauss(0, 0.05), 0.12, 0.96)
                    ok = rng.random() < p
                    chosen = opts[correct] if ok else rng.choice([o for i, o in enumerate(opts) if i != correct])
                    score += 1 if ok else 0
                    answers.append({"submission_id": sub.id, "question_id": qq.id, "selected_option_id": chosen.id, "is_correct": ok,
                                    "marks_earned": 1 if ok else 0, "institution_id": institution_id, "created_at": at})
                sub.total_score = score
                quiz_attempts += 1
            db.flush()
            _bulk(db, QuizSubmissionAnswer, answers)
        if rng.random() < 0.5:
            picks = rng.sample(bank, k=min(4, len(bank)))
            dq = Quiz(course_id=course.id, created_by_id=teacher.id, title=f"{cs.name}: AI-drafted quiz (draft)", description="Drafted with the AI assistant. Review before publishing.",
                      deadline=now + timedelta(days=12), total_marks=len(picks), difficulty="Medium", status="draft", created_at=now - timedelta(hours=rng.randint(1, 18)))
            db.add(dq)
            db.flush()
            for order, (text, options, correct) in enumerate(picks):
                qq = QuizQuestion(quiz_id=dq.id, question_text=text, marks=1, order=order)
                db.add(qq)
                db.flush()
                for oi, opt in enumerate(options):
                    db.add(QuizOption(question_id=qq.id, option_text=opt, is_correct=(oi == correct), order=oi))
    db.flush()

    # 8. chatroom, polls, feedback, reviews
    chat_rows: List[dict] = []
    review_count = dispute_count = 0
    for row in course_rows:
        course, teacher, subject = row["course"], row["teacher"], row["subject"]
        first_teacher_msg = None
        for k in range(rng.randint(14, 26)):
            at = term_start + timedelta(days=rng.randint(0, weeks * 7 - 2), hours=rng.randint(8, 21), minutes=rng.randint(0, 59))
            if at > now:
                at = now - timedelta(hours=k + 1)
            by_teacher = rng.random() < 0.3 or k == 0
            sender = teacher if by_teacher else (rng.choice(row["students"]) if row["students"] else teacher)
            text = rng.choice(content.CHATROOM_TEXTS_TEACHER if by_teacher else content.CHATROOM_TEXTS_STUDENT)
            if k == 0:
                text = f"Welcome to {course.name}. Class meets {', '.join(json.loads(course.schedule_days))} at {course.schedule_time}."
            m = ChatRoomMessage(course_id=course.id, sender_id=sender.id, sender_email=sender.email, sender_role=sender.role.value, content=text,
                                message_type="announcement" if (by_teacher and k == 0) else "text", is_pinned=(k == 0), is_announcement=(by_teacher and k == 0),
                                created_at=at, updated_at=at)
            db.add(m)
        poll = ChatRoomPoll(course_id=course.id, created_by_id=teacher.id, question="Which day works best for an extra revision session?",
                            options=[{"id": 1, "text": "Saturday morning"}, {"id": 2, "text": "Sunday evening"}, {"id": 3, "text": "Not needed"}],
                            is_closed=False, created_at=now - timedelta(days=4))
        db.add(poll)
        db.flush()
        db.add(ChatRoomMessage(course_id=course.id, sender_id=teacher.id, sender_email=teacher.email, sender_role=teacher.role.value,
                               content=poll.question, message_type="poll", poll_id=poll.id, created_at=now - timedelta(days=4), updated_at=now - timedelta(days=4)))
        for s in row["students"]:
            if rng.random() < 0.55:
                db.add(ChatRoomPollVote(poll_id=poll.id, user_id=s.id, option_id=rng.choice([1, 1, 2, 2, 3]), voted_at=now - timedelta(days=rng.randint(0, 3))))
        for s in row["students"]:
            for w in range(weeks - 6, weeks):
                if rng.random() < 0.28:
                    week_start = (term_start + timedelta(weeks=w)).date()
                    base = _clamp(rng.gauss(4.1 if s.ability > 55 else 3.4, 0.6), 1.5, 5.0)
                    db.add(WeeklyCourseFeedback(student_id=s.id, course_id=course.id, week_start=week_start, rating_overall=round(base, 1),
                                                rating_clarity=round(_clamp(base + rng.gauss(0, .3), 1, 5), 1), rating_engagement=round(_clamp(base + rng.gauss(0, .3), 1, 5), 1),
                                                rating_pace=round(_clamp(base - 0.3 + rng.gauss(0, .3), 1, 5), 1), difficulty_level=rng.choice(["just_right", "just_right", "too_hard", "too_easy"]),
                                                feedback_text=rng.choice(content.WEEKLY_FEEDBACK_TEXTS) if rng.random() < 0.5 else None, sentiment_score=round(rng.uniform(-0.2, 0.9), 2),
                                                created_at=term_start + timedelta(weeks=w, days=5)))
            for up in row["uploads"]:
                if rng.random() < 0.18:
                    base = _clamp(rng.gauss(4.2, 0.6), 1.5, 5.0)
                    db.add(LectureFeedback(upload_id=up.id, course_id=course.id, student_id=s.id, rating_overall=round(base, 1), rating_clarity=round(base, 1),
                                           rating_pace=round(_clamp(base - 0.4, 1, 5), 1), rating_usefulness=round(_clamp(base + 0.2, 1, 5), 1),
                                           difficulty_level="just_right", feedback_text="Helpful notes." if rng.random() < 0.5 else None, sentiment_score=0.5))
            if rng.random() < 0.3:
                base = _clamp(rng.gauss(4.3 if teacher.id % 4 else 2.8, 0.5), 1.0, 5.0)
                status = rng.choices(["approved", "pending", "flagged"], [0.7, 0.25, 0.05])[0]
                db.add(TeacherReview(teacher_id=teacher.id, course_id=course.id, reviewer_id=s.id, semester=course.semester, year=course.year,
                                     rating_overall=round(base, 1), rating_clarity=round(base, 1), rating_knowledge=round(_clamp(base + .3, 1, 5), 1),
                                     rating_engagement=round(base, 1), rating_support=round(_clamp(base - .2, 1, 5), 1), rating_communication=round(base, 1),
                                     rating_practical=round(base, 1), review_text=rng.choice(content.FEEDBACK_REVIEW_TEXTS) if rng.random() < 0.65 else None,
                                     sentiment_score=round(_clamp((base - 3) / 2, -1, 1), 2), ai_anomaly_score=round(rng.uniform(0.0, 0.25 if status != "flagged" else 0.8), 2),
                                     is_spam=False, is_verified_student=True, moderation_status=status, sessions_at_review=rng.randint(8, 30),
                                     created_at=now - timedelta(days=rng.randint(1, 30))))
                review_count += 1
    db.flush()
    low = db.query(TeacherReview).filter(TeacherReview.rating_overall < 3.3).first()
    if low:
        db.add(ReviewDispute(review_id=low.id, teacher_id=low.teacher_id, reason="This review describes a session I did not teach.", status="open", created_at=now - timedelta(days=2)))
        dispute_count += 1

    # 9. tutor chat sessions (cited and not-in-material answers) -> bulk
    sessions_made = 0
    for row in course_rows:
        course, subject = row["course"], row["subject"]
        uploads = row["uploads"]
        for s in rng.sample(row["students"], k=max(0, int(len(row["students"]) * 0.4))):
            for _ in range(rng.randint(1, 2)):
                started = now - timedelta(days=rng.randint(1, weeks * 7 - 3), hours=rng.randint(0, 20))
                cs_row = ChatSession(course_id=course.id, user_id=s.id, title="", created_at=started)
                db.add(cs_row)
                db.flush()
                msgs = []
                title = None
                t = started
                for q_index in range(rng.randint(1, 3)):
                    t += timedelta(minutes=rng.randint(1, 6))
                    if rng.random() < 0.2:
                        question, answer, sources = rng.choice(subject["unanswered"]), "That isn't covered in your course material, so I can't answer it reliably. Please ask your teacher.", None
                    else:
                        question, answer, doc_index = rng.choice(subject["qa"])
                        up = uploads[min(doc_index, len(uploads) - 1)]
                        sources = json.dumps([{"ref": 1, "upload_id": up.id, "file_name": up.name, "page": rng.randint(1, 2), "snippet": answer[:120]}])
                        answer = f"{answer} [1]"
                    title = title or question[:80]
                    msgs.append({"session_id": cs_row.id, "role": "user", "content": question, "sources": None, "institution_id": institution_id, "created_at": t})
                    t += timedelta(seconds=rng.randint(4, 14))
                    msgs.append({"session_id": cs_row.id, "role": "assistant", "content": answer, "sources": sources, "institution_id": institution_id, "created_at": t})
                    chat_rows.append({"user": s, "course_id": course.id, "at": t, "session": cs_row.id})
                cs_row.title = title or "Conversation"
                _bulk(db, ChatMessage, msgs)
                sessions_made += 1
    db.flush()

    # 10. audit log + AI usage (bulk)
    audit: List[dict] = []

    def log(user: _Person, action: str, at: datetime, course_id=None, rtype=None, rid=None, rname=None, details=None):
        if at.tzinfo is None:                      # SQLite hands datetimes back naive
            at = at.replace(tzinfo=timezone.utc)
        audit.append({"user_id": user.id, "user_email": user.email, "user_role": _role_label(user.role), "action": action, "resource_type": rtype,
                      "resource_id": rid, "resource_name": rname, "course_id": course_id, "details": details, "ip_address": None,
                      "institution_id": institution_id, "created_at": at})

    course_by_id = {r["course"].id: r for r in course_rows}
    for person in people:
        for day in range(weeks * 7):
            date = term_start + timedelta(days=day)
            if date > now:
                break
            weekday = date.weekday()
            p = person.engagement * (0.78 if weekday < 5 else 0.22)
            if rng.random() > p:
                continue
            at = date + timedelta(hours=rng.randint(7, 21), minutes=rng.randint(0, 59))
            if at > now:
                continue
            log(person, "LOGIN", at)
            if person.role == UserRole.ADMIN:
                continue
            course_ids = person.courses if person.role == UserRole.STUDENT else [r["course"].id for r in course_rows if r["teacher"].id == person.id]
            if not course_ids:
                continue
            for k in range(rng.randint(2, 7)):
                ping = at + timedelta(minutes=5 * (k + 1))
                if ping < now:
                    log(person, "SESSION", ping, course_id=rng.choice(course_ids))
    for entry in chat_rows:
        log(entry["user"], "CHAT", entry["at"], course_id=entry["course_id"], rtype="CHAT_SESSION", rid=entry["session"])
    for row in course_rows:
        teacher = row["teacher"]
        for a in row["assignments"]:
            log(teacher, "CREATE", a.created_at, course_id=row["course"].id, rtype="ASSIGNMENT", rid=a.id, rname=a.title)
        for up in row["uploads"]:
            log(teacher, "UPLOAD", up.upload_time, course_id=row["course"].id, rtype="UPLOAD", rid=up.id, rname=up.name, details={"is_course_material": True})
    person_by_id = {p.id: p for p in people}
    assignment_by_id = {a.id: a for r in course_rows for a in r["assignments"]}
    for sub in db.query(AssignmentSubmission).all():
        student = person_by_id.get(sub.student_id)
        a = assignment_by_id.get(sub.assignment_id)
        if student and a:
            log(student, "SUBMIT", sub.submission_time, course_id=a.course_id, rtype="ASSIGNMENT", rid=a.id, rname=a.title, details={"submission_id": sub.id})
    for when, what in ((now - timedelta(days=weeks * 7 - 1), "semester configuration"), (now - timedelta(days=weeks * 7 - 2), "rooms")):
        log(admin, "UPDATE", when, rtype="SETTINGS", rname=what)
    audit.sort(key=lambda r: r["created_at"])
    _bulk(db, AuditLog, audit)

    ai_rows = []
    n_ai = spec.n_students * 3 + spec.n_teachers * 14
    for _ in range(n_ai):
        who = rng.choice(teachers) if rng.random() < 0.35 else rng.choice(students)
        task = rng.choices(["chat", "practice", "quiz", "assignment", "fast"], [0.62, 0.12, 0.1, 0.06, 0.1])[0] if who.role == UserRole.STUDENT else \
            rng.choices(["quiz", "assignment", "chat", "exam", "fast"], [0.35, 0.25, 0.2, 0.05, 0.15])[0]
        at = now - timedelta(days=int(abs(rng.gauss(0, 1)) * 18) % (weeks * 7), hours=rng.randint(0, 20), minutes=rng.randint(0, 59))
        ai_rows.append({"user_id": who.id, "task": task, "model": rng.choice(MODEL_NAMES), "institution_id": institution_id, "created_at": min(at, now)})
    # a handful of calls today so the quota meter is not empty
    for _ in range(max(3, spec.n_students // 10)):
        who = rng.choice(students)
        ai_rows.append({"user_id": who.id, "task": "chat", "model": MODEL_NAMES[1], "institution_id": institution_id, "created_at": now - timedelta(minutes=rng.randint(1, 600))})
    _bulk(db, AiUsage, ai_rows)

    db.commit()
    totals = {
        "users": len(people), "courses": len(course_rows), "submissions": submissions_total, "graded": graded_total, "quiz_attempts": quiz_attempts,
        "tutor_sessions": sessions_made, "audit_rows": len(audit), "ai_calls": len(ai_rows), "reviews": review_count, "disputes": dispute_count,
        "indexed_pdfs": indexed,
    }
    logins = {
        "admin": admin.email,
        "teachers": [t.email for t in teachers[:3]],
        "students": [s.email for s in students[:3]],
    }
    db.close()
    try:
        import shutil

        shutil.rmtree(ext_dir, ignore_errors=True)
    except Exception:  # noqa: BLE001 - temp dir cleanup only
        pass
    return {"slug": spec.slug, "name": spec.name, "institution_id": institution_id, "totals": totals, "logins": logins,
            "addons": list(spec.addons)}


# ── orchestration ─────────────────────────────────────────────────────────────

def institution_exists(slug: str, session_factory=None) -> Optional[int]:
    from app.core import database
    from app.models.institution import Institution

    db = (session_factory or database.SessionLocal)()
    try:
        with unscoped(db):
            row = db.query(Institution.id).filter(Institution.slug == slug).first()
            return row[0] if row else None
    finally:
        db.close()


def purge(slug: str, session_factory=None) -> None:
    from app.api.functions.institution import purge_institution
    from app.core import database

    iid = institution_exists(slug, session_factory)
    if iid is None:
        return
    db = (session_factory or database.SessionLocal)()
    try:
        purge_institution(db, iid)
    finally:
        db.close()


def run(specs: Sequence[InstSpec], *, reset: bool = False, seed: int = 2026, index_pdfs: bool = True, write_files: bool = True,
        session_factory=None) -> List[dict]:
    results: List[dict] = []
    for spec in specs:
        existing = institution_exists(spec.slug, session_factory)
        if existing is not None and not reset:
            results.append({"slug": spec.slug, "name": spec.name, "skipped": True, "institution_id": existing})
            continue
        if existing is not None:
            purge(spec.slug, session_factory)
        results.append(seed_institution(spec, seed=seed, index_pdfs=index_pdfs, write_files=write_files, session_factory=session_factory))
    return results


def format_credentials(results: List[dict]) -> str:
    lines = ["", f"Demo password for every account below: {DEMO_PASSWORD}", ""]
    width = max([len(r.get("name", "")) for r in results] + [12])
    for r in results:
        if r.get("skipped"):
            lines.append(f"{r['name']:<{width}}  (already exists; use --reset to rebuild)")
            continue
        t, lg = r["totals"], r["logins"]
        lines.append(f"{r['name']}  [{r['slug']}]")
        if r.get("addons"):
            lines.append(f"  add-ons   {', '.join(r['addons'])} (enabled by the platform administrator)")
        lines.append(f"  admin     {lg['admin']}")
        for e in lg["teachers"]:
            lines.append(f"  teacher   {e}")
        for e in lg["students"]:
            lines.append(f"  student   {e}")
        lines.append(f"  data      {t['users']} users, {t['courses']} courses, {t['submissions']} submissions ({t['graded']} graded), {t['quiz_attempts']} quiz attempts, "
                     f"{t['tutor_sessions']} tutor chats, {t['audit_rows']} activity rows, {t['ai_calls']} AI calls, {t['indexed_pdfs']} PDFs indexed")
        lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Create demo institutions with realistic data.")
    parser.add_argument("--reset", action="store_true", help="delete and recreate institutions that already exist")
    parser.add_argument("--only", help="comma separated slugs: " + ", ".join(ALL_SPECS))
    parser.add_argument("--force", action="store_true", help="allow running when ENVIRONMENT=production")
    parser.add_argument("--no-index", action="store_true", help="do not build the tutor's vector indexes for the PDFs")
    parser.add_argument("--no-files", action="store_true", help="do not write submission files (PDF materials are always written)")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)

    if os.getenv("ENVIRONMENT", "development").lower() == "production" and not args.force:
        print("Refusing to create demo data with ENVIRONMENT=production (use --force if you really mean it).", file=sys.stderr)
        return 2
    slugs = [s.strip() for s in args.only.split(",")] if args.only else list(ALL_SPECS)
    unknown = [s for s in slugs if s not in ALL_SPECS]
    if unknown:
        print(f"Unknown institution(s): {', '.join(unknown)}. Choose from {', '.join(ALL_SPECS)}", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    started = datetime.now()
    results = run([ALL_SPECS[s] for s in slugs], reset=args.reset, seed=args.seed, index_pdfs=not args.no_index, write_files=not args.no_files)
    print(format_credentials(results))
    print(f"Done in {(datetime.now() - started).total_seconds():.0f}s. Log in at the frontend with any account above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
