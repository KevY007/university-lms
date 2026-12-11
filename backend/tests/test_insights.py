"""Analytics endpoints: numbers, permissions, draft hiding and cross-institution isolation."""
import json

import pytest

from tests.insight_fixtures import build_school


@pytest.fixture
def school(mt):
    inst = mt.new_institution("Alpha School", "alpha")
    ids = build_school(mt, inst, "alpha")
    heads = {
        "admin": mt.login(ids.admin_email),
        "teacher": mt.login(ids.teacher_email),
        "other_teacher": mt.login(ids.other_teacher_email),
        "student0": mt.login(ids.student_emails[0]),
        "student4": mt.login(ids.student_emails[4]),
    }
    return mt, ids, heads


# ── institution (admin) ───────────────────────────────────────────────────────

def test_institution_insights_numbers(school):
    mt, ids, heads = school
    r = mt.client.get("/insights/institution?range=30d", headers=heads["admin"])
    assert r.status_code == 200, r.text
    d = r.json()
    h = d["headline"]
    assert (h["students"], h["teachers"], h["admins"]) == (5, 2, 1)
    assert h["active_courses"] == 1 and h["enrolments"] == 5
    assert h["published_assignments"] == 3          # the draft is not counted (A1, A2, upcoming)
    assert h["published_quizzes"] == 1
    fill = d["enrolment_by_course"][0]
    assert (fill["seats"], fill["enrolled"], fill["fill_pct"]) == (10, 5, 50.0)
    assert d["range"]["days"] == 30 and len(d["enrolment_trend"]) == 30
    assert d["enrolment_trend"][-1]["cumulative"] == 5
    assert sum(p["new"] for p in d["enrolment_trend"]) == 5
    room = d["room_utilisation"]["rooms"][0]
    assert room["booked_hours_per_week"] == 3.5 and room["booked_slots"] == 2
    assert room["utilisation_pct"] == round(3.5 / 60 * 100, 1)
    assert room["hours_by_day"]["Mon"] == 2.0
    work = d["work"]
    assert work["ungraded_submissions"] == 1 and work["oldest_ungraded"][0]["waiting"] == 1
    assert work["average_grading_turnaround_hours"] is not None
    ai = d["ai_usage"]
    assert ai["in_range"] == 3 and ai["used_today"] == 2 and ai["enabled"] is True
    assert {t["label"]: t["count"] for t in ai["by_task"]} == {"chat": 2, "quiz": 1}
    au = d["active_users"]
    # seeded: students 0-2 + the teacher; the fixture logging in also records admin, the other teacher and student 4;
    # the 40-day-old login of student 3 is outside the range
    assert au["distinct_in_range"] == 7
    assert len(au["daily"]) == 30 and au["weekly"]


def test_institution_insights_ranges_and_validation(school):
    mt, ids, heads = school
    for key, days in (("90d", 90),):
        d = mt.client.get(f"/insights/institution?range={key}", headers=heads["admin"]).json()
        assert d["range"]["days"] == days and len(d["enrolment_trend"]) == days
    assert mt.client.get("/insights/institution?range=term", headers=heads["admin"]).status_code == 200
    assert mt.client.get("/insights/institution?range=7d", headers=heads["admin"]).status_code == 422


def test_institution_insights_admin_only(school):
    mt, ids, heads = school
    assert mt.client.get("/insights/institution", headers=heads["teacher"]).status_code == 403
    assert mt.client.get("/insights/institution", headers=heads["student0"]).status_code == 403
    assert mt.client.get("/insights/institution").status_code == 401


def test_institution_insights_ignore_other_institutions(mt):
    a = mt.new_institution("Alpha", "alpha")
    b = mt.new_institution("Bravo", "bravo")
    ia = build_school(mt, a, "alpha")
    build_school(mt, b, "bravo")
    before = mt.client.get("/insights/institution", headers=mt.login(ia.admin_email)).json()
    assert before["headline"]["students"] == 5 and before["headline"]["active_courses"] == 1
    assert [c["name"] for c in before["enrolment_by_course"]] == ["alpha Chemistry"]
    assert all("bravo" not in room["name"] for room in before["room_utilisation"]["rooms"])
    assert before["ai_usage"]["in_range"] == 3


def test_quiet_courses_lists_courses_without_recent_activity(mt):
    inst = mt.new_institution("Quiet", "quiet")
    from datetime import datetime, timedelta, timezone

    from app.models.course import Course

    tid = mt.add_user(inst, "q-t@ins.test", "FACULTY")
    aid = mt.add_user(inst, "q-a@ins.test", "ADMIN")
    db = mt.tenant_db(inst)
    old = datetime.now(timezone.utc) - timedelta(days=200)
    db.add(Course(name="Sleepy course", instructor_id=tid, max_seats=5, created_at=old))
    db.commit()
    db.close()
    d = mt.client.get("/insights/institution", headers=mt.login("q-a@ins.test")).json()
    assert [q["name"] for q in d["quiet_courses"]] == ["Sleepy course"]
    assert d["quiet_courses"][0]["last_activity"] is None


# ── course (teacher / admin) ──────────────────────────────────────────────────

def test_course_insights_numbers_and_draft_hiding(school):
    mt, ids, heads = school
    r = mt.client.get(f"/insights/course/{ids.course_id}", headers=heads["teacher"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["course"]["enrolled"] == 5 and d["drafts_hidden"] == 2
    titles = {a["title"] for a in d["assignments"]}
    assert not any("DRAFT" in t for t in titles) and not any("DRAFT" in q["title"] for q in d["quizzes"])
    a1 = next(a for a in d["assignments"] if a["id"] == ids.a1_id)
    assert (a1["expected"], a1["submitted"], a1["submission_rate_pct"]) == (5, 4, 80.0)
    assert a1["late"] == 1 and a1["graded"] == 3 and a1["average_pct"] == 60.0
    assert a1["plagiarism_flagged"] == 1 and a1["plagiarism_checked"] is True
    a2 = next(a for a in d["assignments"] if a["id"] == ids.a2_id)
    assert a2["average_pct"] == 65.0 and a2["submission_rate_pct"] == 40.0
    q = d["quizzes"][0]
    assert q["attempts"] == 4 and q["attempt_rate_pct"] == 80.0 and q["average_pct"] == 50.0
    assert q["hardest_questions"][0]["text"].endswith("Question 4") and q["hardest_questions"][0]["correct_pct"] == 25.0
    assert d["hardest_questions"][0]["correct_pct"] == 25.0
    assert d["plagiarism"] == {"assignments_checked": 1, "flagged_submissions": 1, "highest_similarity_pct": 88.0}
    dist = d["grade_distribution"]
    assert sum(b["count"] for b in dist["buckets"]) == dist["graded_students"] == 4
    assert dist["average_pct"] is not None and dist["median_pct"] is not None


def test_course_insights_at_risk_reasons(school):
    mt, ids, heads = school
    d = mt.client.get(f"/insights/course/{ids.course_id}", headers=heads["teacher"]).json()
    by_email = {s["email"]: s for s in d["at_risk"]}
    never = by_email[ids.student_emails[4]]                      # no work at all (they logged in for the test, so not inactive)
    codes = {r["code"] for r in never["reasons"]}
    assert codes == {"MISSING_WORK"} and never["average_pct"] is None and never["missing_items"] == 3
    long_gone = by_email[ids.student_emails[3]]
    assert any(r["code"] == "INACTIVE" and "40 days" in r["detail"] for r in long_gone["reasons"])
    assert ids.student_emails[0] not in by_email                   # strong and active: not at risk
    assert d["at_risk"][0]["reasons"]                              # every entry explains itself


def test_course_insights_tutor_usage_is_anonymous(school):
    mt, ids, heads = school
    r = mt.client.get(f"/insights/course/{ids.course_id}", headers=heads["teacher"])
    t = r.json()["tutor"]
    assert (t["questions_asked"], t["answered_from_material"], t["without_material_sources"]) == (3, 1, 2)
    assert t["answered_from_material_pct"] == 33.3
    assert t["top_unanswered"] == [{"question": "Who won the World Cup in 2010?", "times_asked": 2}]
    body = r.text
    assert "Sam" not in json.dumps(t)                              # the asking student's name is not in the tutor section


def test_course_insights_engagement_series(school):
    mt, ids, heads = school
    d = mt.client.get(f"/insights/course/{ids.course_id}?range=30d", headers=heads["teacher"]).json()
    assert len(d["engagement"]) == 30
    assert sum(p["active_students"] for p in d["engagement"]) == 3
    assert sum(p["tutor_questions"] for p in d["engagement"]) == 3
    assert sum(p["submissions"] for p in d["engagement"]) == 6 + 4    # 6 assignment submissions + 4 quiz attempts


def test_course_insights_permissions(school):
    mt, ids, heads = school
    url = f"/insights/course/{ids.course_id}"
    assert mt.client.get(url, headers=heads["admin"]).status_code == 200
    assert mt.client.get(url, headers=heads["other_teacher"]).status_code == 403
    assert mt.client.get(url, headers=heads["student0"]).status_code == 403
    assert mt.client.get(url).status_code == 401
    assert mt.client.get("/insights/course/99999", headers=heads["admin"]).status_code == 404


def test_course_insights_foreign_course_is_404(mt):
    a = mt.new_institution("Alpha", "alpha")
    b = mt.new_institution("Bravo", "bravo")
    ia = build_school(mt, a, "alpha")
    ib = build_school(mt, b, "bravo")
    for who in (ia.admin_email, ia.teacher_email):
        assert mt.client.get(f"/insights/course/{ib.course_id}", headers=mt.login(who)).status_code == 404


# ── student ───────────────────────────────────────────────────────────────────

def test_my_insights_progress_and_attention(school):
    mt, ids, heads = school
    d = mt.client.get("/insights/me", headers=heads["student0"]).json()
    assert d["summary"]["courses"] == 1
    course = d["courses"][0]
    assert course["graded_items"] == 3                        # A1 80%, A2 90%, quiz 100%
    assert course["average_pct"] == 90.0
    assert course["course_average_pct"] is not None and course["standing"] in {"above", "near", "below"}
    assert course["total_items"] == 4                        # draft assignment + draft quiz excluded
    assert [u["title"] for u in d["upcoming"]] == ["alpha Next essay"]
    assert d["needs_attention"] == []
    assert len(d["trend"]) == 3 and d["trend"] == sorted(d["trend"], key=lambda t: t["date"])
    d4 = mt.client.get("/insights/me", headers=heads["student4"]).json()
    reasons = {(i["reason"], i["title"]) for i in d4["needs_attention"]}
    assert ("overdue", "alpha Lab report") in reasons and d4["summary"]["overdue"] == 3


def test_my_insights_low_scores_flagged_and_anonymous_average(mt):
    inst = mt.new_institution("Alpha", "alpha")
    ids = build_school(mt, inst, "alpha")
    d = mt.client.get("/insights/me", headers=mt.login(ids.student_emails[2])).json()
    assert any(i["reason"] == "low_score" for i in d["needs_attention"])     # 40% on the lab report, 25%... below 50
    raw = json.dumps(d)
    for name in ("Sam", "Mia", "Leo", "Ivy", "Raj"):
        assert f'"{name}' not in raw or name == "Leo"                      # no classmate names (Leo is the caller)


def test_course_average_hidden_with_too_few_peers(mt):
    inst = mt.new_institution("Tiny", "tiny")
    from datetime import datetime, timedelta, timezone

    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course import Course
    from app.models.course_upload import CourseUpload
    from app.models.registered_course import RegisteredCourse

    tid = mt.add_user(inst, "tiny-t@ins.test", "FACULTY")
    s1 = mt.add_user(inst, "tiny-s1@ins.test", "STUDENT")
    s2 = mt.add_user(inst, "tiny-s2@ins.test", "STUDENT")
    db = mt.tenant_db(inst)
    now = datetime.now(timezone.utc)
    c = Course(name="Tiny course", instructor_id=tid, max_seats=5)
    db.add(c)
    db.flush()
    up = CourseUpload(course_id=c.id, uploader_id=s1, name="w.txt", location="m/w.txt")
    db.add_all([RegisteredCourse(user_id=s1, course_id=c.id), RegisteredCourse(user_id=s2, course_id=c.id), up])
    db.flush()
    a = Assignment(course_id=c.id, created_by_id=tid, title="One", deadline=now - timedelta(days=1), total_marks=10, status="published")
    db.add(a)
    db.flush()
    for sid, g in ((s1, 9), (s2, 3)):
        db.add(AssignmentSubmission(assignment_id=a.id, student_id=sid, upload_id=up.id, submission_time=now - timedelta(days=2), grade=g, graded_at=now))
    db.commit()
    db.close()
    d = mt.client.get("/insights/me", headers=mt.login("tiny-s1@ins.test")).json()
    assert d["courses"][0]["average_pct"] == 90.0 and d["courses"][0]["course_average_pct"] is None and d["courses"][0]["standing"] is None


def test_my_insights_students_only(school):
    mt, ids, heads = school
    assert mt.client.get("/insights/me", headers=heads["teacher"]).status_code == 403
    assert mt.client.get("/insights/me", headers=heads["admin"]).status_code == 403
    assert mt.client.get("/insights/me").status_code == 401


def test_student_with_no_courses_gets_empty_progress(mt):
    inst = mt.new_institution("Empty", "empty")
    mt.add_user(inst, "e-s@ins.test", "STUDENT")
    d = mt.client.get("/insights/me", headers=mt.login("e-s@ins.test")).json()
    assert d["courses"] == [] and d["summary"]["courses"] == 0 and d["summary"]["overall_average_pct"] is None
