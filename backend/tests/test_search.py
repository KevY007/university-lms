"""Global search: role-scoped results, LIKE-wildcard safety, ranking and institution isolation."""
import pytest

from app.models.announcement import Announcement
from app.models.course import Course
from app.models.course_upload import CourseUpload
from app.models.registered_course import RegisteredCourse
from tests.insight_fixtures import build_school


def _titles(resp, type_):
    return [r["title"] for r in resp.json()["results"] if r["type"] == type_]


@pytest.fixture
def world(mt):
    inst = mt.new_institution("Alpha", "alpha")
    ids = build_school(mt, inst, "alpha")
    ids.solo_id = mt.add_user(inst, "alpha-solo@ins.test", "STUDENT", first_name="Zed", last_name="Solo")
    db = mt.tenant_db(inst)
    # a second course (other teacher) the first student is NOT in, an inactive one, and punctuation-heavy names
    other = Course(name="alpha Organic Chemistry", instructor_id=ids.other_teacher_id, semester="Fall", year=2026, max_seats=5)
    old = Course(name="alpha Chemistry 2019", instructor_id=ids.other_teacher_id, semester="Spring", year=2019, max_seats=5, is_active=False)
    under = Course(name="alpha Algebra_1", instructor_id=ids.teacher_id, semester="Fall", year=2026)
    plain = Course(name="alpha AlgebraX1", instructor_id=ids.teacher_id, semester="Fall", year=2026)
    db.add_all([other, old, under, plain])
    db.flush()
    db.add(RegisteredCourse(user_id=ids.student_ids[4], course_id=other.id))
    db.add(RegisteredCourse(user_id=ids.solo_id, course_id=other.id))
    db.add(Announcement(course_id=other.id, author_id=ids.other_teacher_id, title="alpha Organic exam moved", body="secret room change"))
    db.add(CourseUpload(course_id=other.id, uploader_id=ids.other_teacher_id, name="alpha organic notes.pdf", location="m/o.pdf", is_course_material=True))
    db.commit()
    ids.other_course_id, ids.old_course_id = other.id, old.id
    db.close()
    heads = {
        "admin": mt.login(ids.admin_email), "teacher": mt.login(ids.teacher_email), "other_teacher": mt.login(ids.other_teacher_email),
        "s0": mt.login(ids.student_emails[0]), "s4": mt.login(ids.student_emails[4]),
    }
    return mt, ids, heads


def test_input_validation(world):
    mt, ids, heads = world
    assert mt.client.get("/search?q=a", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/search?q=%20%20", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/search?q=ab&types=courses,wizards", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/search?q=" + "x" * 101, headers=heads["s0"]).status_code == 422
    assert mt.client.get("/search?q=ab&limit=0", headers=heads["s0"]).status_code == 422
    assert mt.client.get("/search?q=ab").status_code == 401


def test_like_wildcards_are_literal(world):
    mt, ids, heads = world
    r = mt.client.get("/search", params={"q": "a_1", "types": "courses"}, headers=heads["admin"])
    assert _titles(r, "courses") == ["alpha Algebra_1"]              # "_" did not match "X"
    assert mt.client.get("/search", params={"q": "%%", "types": "courses"}, headers=heads["admin"]).json()["results"] == []
    assert mt.client.get("/search", params={"q": "\\\\", "types": "courses"}, headers=heads["admin"]).json()["results"] == []


def test_case_insensitive_and_ranked(mt):
    inst = mt.new_institution("Rank", "rank")
    tid = mt.add_user(inst, "r-t@ins.test", "FACULTY")
    aid = mt.add_user(inst, "r-a@ins.test", "ADMIN")
    db = mt.tenant_db(inst)
    for name in ("Biochemistry", "Organic Chemistry", "Chemistry", "Applied physics"):
        db.add(Course(name=name, instructor_id=tid, max_seats=5))
    db.commit()
    db.close()
    r = mt.client.get("/search", params={"q": "CHEM", "types": "courses"}, headers=mt.login("r-a@ins.test"))
    assert _titles(r, "courses") == ["Chemistry", "Organic Chemistry", "Biochemistry"]     # prefix, word-start, inside
    exact = mt.client.get("/search", params={"q": "chemistry", "types": "courses"}, headers=mt.login("r-a@ins.test"))
    assert _titles(exact, "courses")[0] == "Chemistry"


def test_student_rules(world):
    mt, ids, heads = world
    r = mt.client.get("/search", params={"q": "alpha"}, headers=heads["s0"])
    assert r.status_code == 200
    courses = _titles(r, "courses")
    assert "alpha Chemistry" in courses                              # enrolled
    assert "alpha Organic Chemistry" in courses                     # open for registration this term
    assert "alpha Chemistry 2019" not in courses                    # inactive, not enrolled
    hint = {x["title"]: x["href_hint"] for x in r.json()["results"] if x["type"] == "courses"}
    assert hint["alpha Chemistry"] == f"/courses/{ids.course_id}"
    assert hint["alpha Organic Chemistry"] == "/dashboard/student/registration"
    people = _titles(mt.client.get("/search", params={"q": "te", "types": "people"}, headers=heads["s0"]), "people")
    assert people == ["Tess Teacher"]                                # their teacher only: no classmates, no other staff
    mats = _titles(mt.client.get("/search", params={"q": "alpha", "types": "materials"}, headers=heads["s0"]), "materials")
    assert mats == ["alpha Atomic Structure.pdf"]                    # staff-only marking scheme and other course's notes hidden
    anns = _titles(mt.client.get("/search", params={"q": "alpha", "types": "announcements"}, headers=heads["s0"]), "announcements")
    assert anns == ["alpha Lab coats needed"]                        # not the announcement of a course they are not in
    body = mt.client.get("/search", params={"q": "secret", "types": "announcements"}, headers=heads["s0"]).json()
    assert body["results"] == []                                     # body text of a foreign course never matches


def test_student_in_other_course_sees_that_course_content(world):
    mt, ids, heads = world
    anns = _titles(mt.client.get("/search", params={"q": "organic", "types": "announcements"}, headers=heads["s4"]), "announcements")
    assert anns == ["alpha Organic exam moved"]
    people = _titles(mt.client.get("/search", params={"q": "otto", "types": "people"}, headers=heads["s4"]), "people")
    assert people == ["Otto Other"]


def test_teacher_rules(world):
    mt, ids, heads = world
    courses = _titles(mt.client.get("/search", params={"q": "alpha", "types": "courses"}, headers=heads["teacher"]), "courses")
    assert "alpha Chemistry" in courses and "alpha Algebra_1" in courses and "alpha Organic Chemistry" not in courses
    people = _titles(mt.client.get("/search", params={"q": "learner", "types": "people"}, headers=heads["teacher"]), "people")
    assert "Sam Learner" in people and "Raj Learner" in people     # both are in this teacher's course
    assert _titles(mt.client.get("/search", params={"q": "solo", "types": "people"}, headers=heads["teacher"]), "people") == []   # Zed is only in the other teacher's course
    assert _titles(mt.client.get("/search", params={"q": "solo", "types": "people"}, headers=heads["other_teacher"]), "people") == ["Zed Solo"]
    staff = _titles(mt.client.get("/search", params={"q": "otto", "types": "people"}, headers=heads["teacher"]), "people")
    assert staff == ["Otto Other"]
    mats = _titles(mt.client.get("/search", params={"q": "alpha", "types": "materials"}, headers=heads["teacher"]), "materials")
    assert "alpha Marking scheme.pdf" in mats and "alpha organic notes.pdf" not in mats


def test_admin_sees_everything_with_emails(world):
    mt, ids, heads = world
    r = mt.client.get("/search", params={"q": "alpha", "types": "courses,materials,announcements"}, headers=heads["admin"])
    assert "alpha Organic Chemistry" in _titles(r, "courses") and "alpha Chemistry 2019" in _titles(r, "courses")
    assert "alpha organic notes.pdf" in _titles(r, "materials") and "alpha Marking scheme.pdf" in _titles(r, "materials")
    people = mt.client.get("/search", params={"q": "alpha-s0@ins", "types": "people"}, headers=heads["admin"]).json()["results"]
    assert people and people[0]["subtitle"] == "Student · alpha-s0@ins.test"
    non_admin = mt.client.get("/search", params={"q": "alpha-s0@ins", "types": "people"}, headers=heads["teacher"]).json()["results"]
    assert non_admin == []                                           # email search is admin-only


def test_limit_applies_per_type(world):
    mt, ids, heads = world
    r = mt.client.get("/search", params={"q": "alpha", "types": "courses", "limit": 2}, headers=heads["admin"])
    assert len(_titles(r, "courses")) == 2


def test_other_institutions_are_invisible(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    ia, ib = build_school(mt, a, "alpha"), build_school(mt, b, "bravo")
    for who in (ia.admin_email, ia.teacher_email, ia.student_emails[0]):
        h = mt.login(who)
        results = mt.client.get("/search", params={"q": "bravo"}, headers=h).json()["results"]
        assert results == [], (who, results)
        results = mt.client.get("/search", params={"q": "chemistry"}, headers=h).json()["results"]
        assert results and all(x["title"].startswith("alpha") or x["subtitle"] for x in results)
        assert not any("bravo" in (x["title"] + (x["subtitle"] or "")) for x in results)
