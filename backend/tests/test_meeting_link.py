"""Course meeting links: validation, who can set them and who may see them."""
import pytest

from app.utils.meeting_url import normalize_meeting_url
from tests.insight_fixtures import build_school


@pytest.mark.parametrize("value,expected", [
    (None, None), ("", None), ("   ", None),
    ("https://meet.jit.si/chem-class", "https://meet.jit.si/chem-class"),
    ("  https://zoom.us/j/12345?pwd=abc  ", "https://zoom.us/j/12345?pwd=abc"),
])
def test_normalize_accepts(value, expected):
    assert normalize_meeting_url(value) == expected


@pytest.mark.parametrize("value", [
    "http://meet.jit.si/x", "javascript:alert(1)", "JAVASCRIPT:alert(1)", "data:text/html;base64,AAAA", "file:///etc/passwd",
    "ftp://example.com/x", "//meet.jit.si/x", "meet.jit.si/x", "https://", "https://localhost/x",
    "https://user:pass@meet.jit.si/x", "https://meet.jit.si/a b", "https://meet.jit.si/\nx", "https://" + "a" * 600 + ".com",
])
def test_normalize_rejects(value):
    with pytest.raises(ValueError):
        normalize_meeting_url(value)


@pytest.fixture
def school(mt):
    inst = mt.new_institution("Alpha", "alpha")
    ids = build_school(mt, inst, "alpha")
    heads = {
        "admin": mt.login(ids.admin_email), "teacher": mt.login(ids.teacher_email), "other_teacher": mt.login(ids.other_teacher_email),
        "s0": mt.login(ids.student_emails[0]),
    }
    # a student who is NOT enrolled anywhere
    mt.add_user(inst, "alpha-outsider@ins.test", "STUDENT")
    heads["outsider"] = mt.login("alpha-outsider@ins.test")
    return mt, ids, heads


URL = "https://meet.jit.si/alpha-chemistry"


def test_teacher_sets_and_clears_link(school):
    mt, ids, heads = school
    r = mt.client.put(f"/courses/{ids.course_id}/meeting-link/", json={"meeting_url": URL}, headers=heads["teacher"])
    assert r.status_code == 200 and r.json() == {"course_id": ids.course_id, "meeting_url": URL}
    r = mt.client.put(f"/courses/{ids.course_id}/meeting-link/", json={"meeting_url": None}, headers=heads["teacher"])
    assert r.json()["meeting_url"] is None
    assert mt.client.get(f"/courses/{ids.course_id}/", headers=heads["teacher"]).json()["meeting_url"] is None


def test_validation_errors_are_422(school):
    mt, ids, heads = school
    for bad in ("http://insecure.example.com", "javascript:alert(1)", "https://user:pw@x.example.com"):
        r = mt.client.put(f"/courses/{ids.course_id}/meeting-link/", json={"meeting_url": bad}, headers=heads["teacher"])
        assert r.status_code == 422, bad
    assert "https://" in mt.client.put(f"/courses/{ids.course_id}/meeting-link/", json={"meeting_url": "http://x.example.com"}, headers=heads["teacher"]).json()["detail"]


def test_only_course_teacher_or_admin_can_set(school):
    mt, ids, heads = school
    url = f"/courses/{ids.course_id}/meeting-link/"
    body = {"meeting_url": URL}
    assert mt.client.put(url, json=body, headers=heads["other_teacher"]).status_code == 403
    assert mt.client.put(url, json=body, headers=heads["s0"]).status_code == 403
    assert mt.client.put(url, json=body).status_code == 401
    assert mt.client.put(url, json=body, headers=heads["admin"]).status_code == 200


def test_visibility_of_the_link(school):
    mt, ids, heads = school
    mt.client.put(f"/courses/{ids.course_id}/meeting-link/", json={"meeting_url": URL}, headers=heads["teacher"])
    detail = f"/courses/{ids.course_id}/"
    assert mt.client.get(detail, headers=heads["teacher"]).json()["meeting_url"] == URL
    assert mt.client.get(detail, headers=heads["admin"]).json()["meeting_url"] == URL
    assert mt.client.get(detail, headers=heads["s0"]).json()["meeting_url"] == URL                # enrolled
    assert mt.client.get(detail, headers=heads["outsider"]).json()["meeting_url"] is None         # not enrolled
    assert mt.client.get(detail, headers=heads["other_teacher"]).json()["meeting_url"] is None    # another teacher's course

    def link_in(resp):
        data = resp.json()
        items = data["items"] if isinstance(data, dict) else data
        return {c["id"]: c["meeting_url"] for c in items}

    assert link_in(mt.client.get("/courses/", headers=heads["outsider"]))[ids.course_id] is None   # catalogue
    assert link_in(mt.client.get("/courses/", headers=heads["s0"]))[ids.course_id] == URL
    mine = mt.client.get("/courses/my-courses/", headers=heads["s0"]).json()
    assert mine[0]["course"]["meeting_url"] == URL
    by_name = mt.client.get(f"/courses/by-name/alpha Chemistry/", headers=heads["outsider"]).json()
    assert by_name and by_name[0]["meeting_url"] is None


def test_admin_can_set_link_on_create_and_update(school):
    mt, ids, heads = school
    body = {"name": "alpha Online Maths", "instructor_id": ids.teacher_id, "max_seats": 10, "meeting_url": URL,
            "schedules": [{"day": "Fri", "schedule_time": "13:00-14:00", "room_number": None}]}
    created = mt.client.post("/courses/", json=body, headers=heads["admin"])
    assert created.status_code == 200, created.text
    assert created.json()["meeting_url"] == URL
    cid = created.json()["id"]
    bad = mt.client.post("/courses/", json={**body, "name": "alpha Bad", "meeting_url": "http://nope.example.com"}, headers=heads["admin"])
    assert bad.status_code == 422
    upd = mt.client.patch(f"/courses/{cid}/", json={"meeting_url": "https://zoom.us/j/999"}, headers=heads["admin"])
    assert upd.status_code == 200 and upd.json()["meeting_url"] == "https://zoom.us/j/999"
    assert mt.client.patch(f"/courses/{cid}/", json={"meeting_url": "javascript:alert(1)"}, headers=heads["admin"]).status_code == 422


def test_other_institution_cannot_touch_the_link(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    ia, ib = build_school(mt, a, "alpha"), build_school(mt, b, "bravo")
    r = mt.client.put(f"/courses/{ib.course_id}/meeting-link/", json={"meeting_url": URL}, headers=mt.login(ia.teacher_email))
    assert r.status_code == 404
    r = mt.client.put(f"/courses/{ib.course_id}/meeting-link/", json={"meeting_url": URL}, headers=mt.login(ia.admin_email))
    assert r.status_code == 404
