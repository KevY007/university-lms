"""Notification feed: derived items per role, unread logic, draft hiding and isolation."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.announcement import Announcement
from app.models.institution import Institution
from tests.insight_fixtures import build_school


@pytest.fixture
def school(mt):
    inst = mt.new_institution("Alpha School", "alpha")
    ids = build_school(mt, inst, "alpha")
    heads = {
        "admin": mt.login(ids.admin_email), "teacher": mt.login(ids.teacher_email),
        "s0": mt.login(ids.student_emails[0]), "s4": mt.login(ids.student_emails[4]),
    }
    return mt, ids, heads


def _kinds(resp):
    return [i["kind"] for i in resp.json()["items"]]


def test_student_feed_contents(school):
    mt, ids, heads = school
    r = mt.client.get("/notifications?limit=50", headers=heads["s0"])
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    kinds = {i["kind"] for i in items}
    assert {"announcement", "assignment_published", "quiz_published", "due_soon", "graded"} <= kinds
    ann = next(i for i in items if i["kind"] == "announcement")
    assert ann["id"] == f"announcement:{ids.announcement_id}" and ann["title"] == "alpha Lab coats needed"
    assert ann["course_id"] == ids.course_id and ann["href_hint"] == f"/courses/{ids.course_id}?tab=overview"
    due = next(i for i in items if i["kind"] == "due_soon")
    assert "Next essay" in due["title"]
    graded = [i for i in items if i["kind"] == "graded"]
    assert {g["id"].split(":")[1] for g in graded} == {"assignment"} and len(graded) == 2   # A1 and A2 (the quiz is auto-graded)
    assert [i["created_at"] for i in items] == sorted((i["created_at"] for i in items), reverse=True)
    assert not any("DRAFT" in (i["title"] + i["body"]) for i in items)                      # drafts never leak
    ids_seen = [i["id"] for i in items]
    assert len(ids_seen) == len(set(ids_seen))


def test_student_who_submitted_is_not_told_it_is_due(school):
    mt, ids, heads = school
    # student 0 has no submission to the upcoming essay either; give them one and the due-soon item disappears
    from app.models.assignment import AssignmentSubmission
    from app.models.course_upload import CourseUpload

    db = mt.tenant_db(ids.institution_id)
    up = CourseUpload(course_id=ids.course_id, uploader_id=ids.student_ids[0], name="essay.txt", location="m/essay.txt")
    db.add(up)
    db.flush()
    db.add(AssignmentSubmission(assignment_id=ids.upcoming_id, student_id=ids.student_ids[0], upload_id=up.id, submission_time=datetime.now(timezone.utc)))
    db.commit()
    db.close()
    assert "due_soon" not in _kinds(mt.client.get("/notifications?limit=50", headers=heads["s0"]))
    assert "due_soon" in _kinds(mt.client.get("/notifications?limit=50", headers=heads["s4"]))


def test_unread_logic(school):
    mt, ids, heads = school
    first = mt.client.get("/notifications?limit=50", headers=heads["s0"]).json()
    total = len(first["items"])
    assert first["unread"] == total > 0 and first["seen_at"] is None and all(i["unread"] for i in first["items"])
    assert mt.client.get("/notifications/unread-count", headers=heads["s0"]).json() == {"unread": total}
    seen = mt.client.post("/notifications/seen", headers=heads["s0"])
    assert seen.status_code == 200 and seen.json()["unread"] == 0
    after = mt.client.get("/notifications?limit=50", headers=heads["s0"]).json()
    assert after["unread"] == 0 and not any(i["unread"] for i in after["items"]) and after["seen_at"]
    # something new appears after the marker
    db = mt.tenant_db(ids.institution_id)
    db.add(Announcement(course_id=ids.course_id, author_id=ids.teacher_id, title="alpha Fresh news", body="b", created_at=datetime.now(timezone.utc) + timedelta(seconds=2)))
    db.commit()
    db.close()
    again = mt.client.get("/notifications?limit=50", headers=heads["s0"]).json()
    assert again["unread"] == 1 and again["items"][0]["title"] == "alpha Fresh news" and again["items"][0]["unread"] is True
    assert mt.client.get("/notifications/unread-count", headers=heads["s0"]).json() == {"unread": 1}
    # the marker is per user
    assert mt.client.get("/notifications/unread-count", headers=heads["s4"]).json()["unread"] > 1


def test_limit_and_counts_are_independent(school):
    mt, ids, heads = school
    r = mt.client.get("/notifications?limit=2", headers=heads["s0"]).json()
    assert len(r["items"]) == 2 and r["unread"] > 2
    assert mt.client.get("/notifications?limit=0", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/notifications?limit=101", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/notifications").status_code == 401


def test_teacher_feed(school):
    mt, ids, heads = school
    items = mt.client.get("/notifications?limit=50", headers=heads["teacher"]).json()["items"]
    kinds = {i["kind"] for i in items}
    assert {"needs_grading", "plagiarism_flag", "drafts_waiting"} <= kinds
    assert "announcement" not in kinds                                  # they wrote it themselves
    grading = next(i for i in items if i["kind"] == "needs_grading")
    assert grading["title"] == "1 submission to grade" and grading["id"] == f"grading:assignment:{ids.a1_id}"
    drafts = next(i for i in items if i["kind"] == "drafts_waiting")
    assert drafts["title"].startswith("2 drafts")


def test_admin_feed_and_ai_quota_warning(school):
    mt, ids, heads = school
    items = mt.client.get("/notifications?limit=50", headers=heads["admin"]).json()["items"]
    assert "members_joined" in {i["kind"] for i in items}
    assert "ai_quota_warning" not in {i["kind"] for i in items}         # no quota set
    s = mt.Session()
    inst = s.get(Institution, ids.institution_id)
    inst.ai_daily_quota = 2                                              # two calls used today = 100%
    s.commit()
    s.close()
    items = mt.client.get("/notifications?limit=50", headers=heads["admin"]).json()["items"]
    warn = next(i for i in items if i["kind"] == "ai_quota_warning")
    assert warn["body"] == "2 of 2 calls used today"


def test_course_full_for_admin(mt):
    inst = mt.new_institution("Full", "full")
    from app.models.course import Course
    from app.models.registered_course import RegisteredCourse

    tid = mt.add_user(inst, "f-t@ins.test", "FACULTY")
    aid = mt.add_user(inst, "f-a@ins.test", "ADMIN")
    sid = mt.add_user(inst, "f-s@ins.test", "STUDENT")
    db = mt.tenant_db(inst)
    c = Course(name="Tiny room", instructor_id=tid, max_seats=1)
    db.add(c)
    db.flush()
    db.add(RegisteredCourse(user_id=sid, course_id=c.id))
    db.commit()
    db.close()
    items = mt.client.get("/notifications", headers=mt.login("f-a@ins.test")).json()["items"]
    assert any(i["kind"] == "course_full" and i["title"] == "Tiny room is full" for i in items)


def test_feeds_never_cross_institutions(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    ia, ib = build_school(mt, a, "alpha"), build_school(mt, b, "bravo")
    for who in (ia.admin_email, ia.teacher_email, ia.student_emails[0]):
        items = mt.client.get("/notifications?limit=100", headers=mt.login(who)).json()["items"]
        assert items
        assert not any("bravo" in (i["title"] + i["body"]) for i in items), who
        assert all(i["course_id"] in (None, ia.course_id) for i in items), who


def test_platform_admin_cannot_use_tenant_notifications(mt):
    from app.models.user import User

    s = mt.Session()
    from tests.conftest import pwd_context

    s.add(User(email="plat@ins.test", password=pwd_context.hash(mt.password), role="ADMIN", is_platform_admin=True))
    s.commit()
    s.close()
    h = mt.login("plat@ins.test")
    assert mt.client.get("/notifications", headers=h).status_code == 403
    assert mt.client.get("/insights/institution", headers=h).status_code == 403
    assert mt.client.get("/search?q=ab", headers=h).status_code == 403
