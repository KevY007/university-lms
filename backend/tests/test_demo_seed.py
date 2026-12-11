"""The demo-data command: idempotency, determinism, tenant stamping/isolation and usable output."""
import io

import pytest
from sqlalchemy import func, select, text

from app.core.database import Base
from app.seeders import demo
from app.seeders.demo_names import FORBIDDEN, generate_people


def _small(spec, courses=2):
    return demo.shrink(spec, teachers=3, students=8, courses=courses)


def _count_by_institution(mt, table):
    db = mt.Session()
    try:
        return dict(db.execute(select(table.c.institution_id, func.count()).group_by(table.c.institution_id)).all())
    finally:
        db.close()


@pytest.fixture
def seeded(mt):
    results = demo.run([_small(demo.RIVERSIDE), _small(demo.QUILL, courses=2)], index_pdfs=False, write_files=False, session_factory=mt.Session)
    by_slug = {r["slug"]: r for r in results}
    return mt, by_slug


def test_builds_a_populated_institution(seeded):
    mt, r = seeded
    t = r["riverside"]["totals"]
    assert t["users"] == 1 + 3 + 8 and t["courses"] == 2
    assert t["submissions"] > 20 and t["graded"] > 10 and t["quiz_attempts"] > 10 and t["tutor_sessions"] > 0
    assert t["audit_rows"] > 200 and t["ai_calls"] > 10
    assert r["riverside"]["logins"]["admin"] == "admin@riverside.demo"
    text_ = demo.format_credentials(list(r.values()))
    assert demo.DEMO_PASSWORD in text_ and "admin@riverside.demo" in text_ and "admin@quill.demo" in text_


def test_every_row_belongs_to_exactly_the_right_institution(seeded):
    mt, r = seeded
    ids = {r["riverside"]["institution_id"], r["quill"]["institution_id"]}
    db = mt.Session()
    stray = []
    for table in Base.metadata.sorted_tables:
        if "institution_id" not in table.c:
            continue
        bad = db.execute(select(func.count()).select_from(table).where(table.c.institution_id.notin_(ids) | table.c.institution_id.is_(None))).scalar()
        if bad:
            stray.append((table.name, bad))
    db.close()
    assert stray == []
    for name in ("users", "courses", "assignments", "assignment_submissions", "quiz_submission_answers", "audit_logs", "ai_usage", "chat_messages"):
        counts = _count_by_institution(mt, Base.metadata.tables[name])
        assert set(counts) == ids and all(n > 0 for n in counts.values()), name


def test_relationships_never_cross_institutions(seeded):
    mt, r = seeded
    db = mt.Session()
    checks = [
        "SELECT count(*) FROM courses c JOIN users u ON u.id = c.instructor_id WHERE u.institution_id <> c.institution_id",
        "SELECT count(*) FROM registered_courses rc JOIN users u ON u.id = rc.user_id WHERE u.institution_id <> rc.institution_id",
        "SELECT count(*) FROM registered_courses rc JOIN courses c ON c.id = rc.course_id WHERE c.institution_id <> rc.institution_id",
        "SELECT count(*) FROM assignment_submissions s JOIN assignments a ON a.id = s.assignment_id WHERE a.institution_id <> s.institution_id",
        "SELECT count(*) FROM assignment_submissions s JOIN users u ON u.id = s.student_id WHERE u.institution_id <> s.institution_id",
        "SELECT count(*) FROM quiz_submission_answers qa JOIN quiz_submissions qs ON qs.id = qa.submission_id WHERE qs.institution_id <> qa.institution_id",
        "SELECT count(*) FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id WHERE s.institution_id <> m.institution_id",
        "SELECT count(*) FROM audit_logs a JOIN users u ON u.id = a.user_id WHERE u.institution_id <> a.institution_id",
        "SELECT count(*) FROM course_uploads cu JOIN courses c ON c.id = cu.course_id WHERE c.institution_id <> cu.institution_id",
        "SELECT count(*) FROM plagiarism_checks p JOIN assignment_submissions s ON s.id = p.submission_id WHERE s.institution_id <> p.institution_id",
    ]
    for sql in checks:
        assert db.execute(text(sql)).scalar() == 0, sql
    db.close()


def test_rerun_is_idempotent_and_reset_rebuilds(mt):
    spec = _small(demo.QUILL)
    first = demo.run([spec], index_pdfs=False, write_files=False, session_factory=mt.Session)[0]
    users_before = _count_by_institution(mt, Base.metadata.tables["users"])
    again = demo.run([spec], index_pdfs=False, write_files=False, session_factory=mt.Session)[0]
    assert again.get("skipped") is True and again["institution_id"] == first["institution_id"]
    assert _count_by_institution(mt, Base.metadata.tables["users"]) == users_before
    rebuilt = demo.run([spec], reset=True, index_pdfs=False, write_files=False, session_factory=mt.Session)[0]
    assert not rebuilt.get("skipped")
    users_after = _count_by_institution(mt, Base.metadata.tables["users"])
    # exactly one institution's worth of users again: the old data was removed, nothing was duplicated
    assert list(users_after.values()) == list(users_before.values()) and set(users_after) == {rebuilt["institution_id"]}
    assert rebuilt["totals"]["users"] == first["totals"]["users"]


def test_same_seed_gives_the_same_people(mt):
    spec = _small(demo.QUILL)
    a = demo.seed_institution(spec, seed=7, index_pdfs=False, write_files=False, session_factory=mt.Session)
    demo.purge("quill", mt.Session)
    b = demo.seed_institution(spec, seed=7, index_pdfs=False, write_files=False, session_factory=mt.Session)
    assert a["logins"] == b["logins"] and a["totals"]["users"] == b["totals"]["users"]
    demo.purge("quill", mt.Session)
    c = demo.seed_institution(spec, seed=8, index_pdfs=False, write_files=False, session_factory=mt.Session)
    assert c["logins"]["students"] != a["logins"]["students"]


def test_no_reserved_or_real_names():
    import hashlib
    import random
    import re

    taken: set = set()
    people = generate_people(random.Random(1), 400, "x.demo", taken)
    for first, last, email in people:
        for word in re.split(r"[^a-z]+", f"{first} {last} {email}".lower()):
            assert hashlib.sha256(word.encode()).hexdigest() not in FORBIDDEN, "reserved word generated"
    assert len({e for _, _, e in people}) == 400
    with pytest.raises(ValueError):
        demo_names_check = __import__("app.seeders.demo_names", fromlist=["check_not_forbidden"]).check_not_forbidden
        demo_names_check("A", "B", "x@" + bytes.fromhex("72656861616231").decode() + ".demo")   # a reserved word, built at runtime
    for spec in demo.ALL_SPECS.values():
        assert spec.n_students >= 20 and spec.courses and spec.rooms


def test_login_and_visible_through_the_api(seeded):
    mt, r = seeded
    admin = mt.login("admin@riverside.demo", demo.DEMO_PASSWORD)
    ins = mt.client.get("/insights/institution", headers=admin).json()
    assert ins["headline"]["students"] == 8 and ins["headline"]["teachers"] == 3 and ins["headline"]["active_courses"] == 2
    assert ins["ai_usage"]["in_range"] > 0 and ins["active_users"]["distinct_in_range"] > 3
    assert ins["room_utilisation"]["rooms"] and any(room["booked_slots"] for room in ins["room_utilisation"]["rooms"])
    # the other institution's names never appear here
    people = mt.client.get("/search", params={"q": "quill", "types": "courses,people,materials,announcements"}, headers=admin).json()["results"]
    assert people == []
    quill_admin = mt.login("admin@quill.demo", demo.DEMO_PASSWORD)
    assert mt.client.get("/insights/institution", headers=quill_admin).json()["headline"]["students"] == 8
    # a teacher, a student
    teacher_email = r["riverside"]["logins"]["teachers"][0]
    student_email = r["riverside"]["logins"]["students"][0]
    t = mt.login(teacher_email, demo.DEMO_PASSWORD)
    s = mt.login(student_email, demo.DEMO_PASSWORD)
    me = mt.client.get("/insights/me", headers=s).json()
    assert me["courses"] and me["trend"] and me["summary"]["graded"] > 0
    feed = mt.client.get("/notifications?limit=50", headers=s).json()
    assert feed["items"]
    courses = mt.client.get("/courses/my-courses/", headers=t).json()
    cid = mt.client.get("/courses/instructor/" + str(mt.client.get("/users/me/", headers=t).json()["id"]) + "/", headers=t).json()[0]["id"]
    ci = mt.client.get(f"/insights/course/{cid}", headers=t).json()
    assert ci["course"]["enrolled"] > 0 and ci["assignments"] and ci["quizzes"] and ci["grade_distribution"]["graded_students"] > 0
    assert ci["tutor"]["questions_asked"] >= 0 and len(ci["engagement"]) == 30
    # student-facing lists never show the AI drafts the seeder created
    work = mt.client.get(f"/assignments/course/{cid}/", headers=s)
    if work.status_code == 200:
        assert not any(a["title"].endswith("(draft)") for a in work.json())


def test_courses_with_meeting_links(mt):
    spec = demo.shrink(demo.BEACON, teachers=3, students=8, courses=3)
    r = demo.run([spec], index_pdfs=False, write_files=False, session_factory=mt.Session)[0]
    student = mt.login(r["logins"]["students"][0], demo.DEMO_PASSWORD)
    mine = mt.client.get("/courses/my-courses/", headers=student).json()
    links = [c["course"]["meeting_url"] for c in mine]
    assert any(l and l.startswith("https://meet.jit.si/beacon-") for l in links)


def test_materials_are_real_extractable_pdfs(mt, tmp_path, monkeypatch):
    from pypdf import PdfReader

    from app.core import storage as storage_module

    provider = storage_module.LocalStorageProvider(tmp_path)
    monkeypatch.setattr(storage_module, "get_storage", lambda: provider)
    r = demo.seed_institution(_small(demo.QUILL, courses=1), index_pdfs=False, write_files=True, session_factory=mt.Session)
    from app.models.course_upload import CourseUpload

    db = mt.Session()
    mats = db.query(CourseUpload).filter(CourseUpload.institution_id == r["institution_id"], CourseUpload.is_course_material.is_(True)).all()
    assert len(mats) == 2 and all(m.name.endswith(".pdf") for m in mats)
    for m in mats:
        path = provider.resolve(m.location)
        assert path and path.exists() and path.read_bytes().startswith(b"%PDF-1.4")
        text_ = "".join(page.extract_text() for page in PdfReader(io.BytesIO(path.read_bytes())).pages)
        assert len(text_) > 400
    subs = db.query(CourseUpload).filter(CourseUpload.institution_id == r["institution_id"], CourseUpload.is_course_material.is_(False)).count()
    assert subs > 0
    db.close()


def test_production_guard(monkeypatch, capsys):
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert demo.main(["--only", "quill"]) == 2
    assert "Refusing" in capsys.readouterr().err
    assert demo.main(["--only", "nonsense", "--force"]) == 2
