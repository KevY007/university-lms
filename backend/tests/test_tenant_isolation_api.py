"""Institution A must not be able to see, change, delete or reference institution B's data.

Two kinds of proof:
* an automatic probe over EVERY route in the OpenAPI schema that takes an id (GET / DELETE and
  body-less POST/PUT/PATCH), called with B's real ids as each of A's roles;
* hand-written attacks for routes that need a request body (including B's ids smuggled inside
  A's own payloads).
"""
import json
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import func

from app.core.database import Base
from app.main import app

SKIP_PREFIXES = ("/platform", "/public", "/auth", "/institution", "/api/files", "/docs", "/openapi", "/redoc", "/admin")
OK_REFUSALS = {400, 403, 404, 405, 409, 410, 415, 422}


@pytest.fixture
def two(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    heads = {
        "admin": mt.login(wa["admin_email"]),
        "teacher": mt.login(wa["teacher_email"]),
        "student": mt.login(wa["student_email"]),
    }
    return mt, wa, wb, heads


def _row_counts(mt):
    """Row count per (table, institution) for every tenant table."""
    from sqlalchemy import select

    out = {}
    db = mt.Session()  # unscoped on purpose
    for table in Base.metadata.sorted_tables:
        if "institution_id" not in table.c:
            continue
        rows = db.execute(select(table.c.institution_id, func.count()).group_by(table.c.institution_id)).all()
        for inst, n in rows:
            out[(table.name, inst)] = n
    db.close()
    return out


def _empty_list(resp) -> bool:
    """A 200 with an empty list reveals nothing (e.g. search-by-name that matched nothing)."""
    try:
        return resp.status_code == 200 and resp.json() == []
    except ValueError:
        return False


def _param_map(wb):
    return {
        "course_id": wb["course_id"], "assignment_id": wb["assignment_id"], "quiz_id": wb["quiz_id"],
        "upload_id": wb["upload_id"], "user_id": wb["teacher_id"], "instructor_id": wb["teacher_id"],
        "student_id": wb["student_id"], "submission_id": wb["submission_id"], "session_id": wb["chat_session_id"],
        "comment_id": wb["comment_id"], "clo_id": wb["clo_id"], "announcement_id": wb["announcement_id"],
        "message_id": wb["message_id"], "poll_id": wb["poll_id"], "week_id": wb["week_id"],
        "review_id": wb["review_id"], "registration_id": wb["registration_id"], "room_id": wb["room_id"],
        "week_start": "2026-09-07", "course_name": f"{wb['mark']}-course", "dispute_id": 999999,
        "invite_id": 999999,
    }


def _probe_routes(include_param_routes: bool):
    routes = []
    for r in app.routes:
        if not isinstance(r, APIRoute) or r.path.startswith(SKIP_PREFIXES):
            continue
        has_params = "{" in r.path
        if has_params != include_param_routes:
            continue
        for method in sorted(r.methods - {"HEAD", "OPTIONS"}):
            if method != "GET" and (not has_params or r.dependant.body_params):
                continue  # body routes are attacked by hand below
            routes.append((method, r))
    return routes


def _concrete(route, params, token):
    path = route.path
    for name in re.findall(r"\{(\w+)(?::\w+)?\}", path):
        if name not in params:
            return None
        path = re.sub(r"\{" + name + r"(?::\w+)?\}", str(params[name]), path)
    query = {}
    for q in route.dependant.query_params:
        if q.field_info.is_required():
            query[q.name] = token if q.name == "token" else "1"
    return path, query


@pytest.mark.parametrize("role", ["admin", "teacher", "student"])
def test_id_routes_never_expose_or_change_other_institutions_data(two, role):
    mt, wa, wb, heads = two
    params = _param_map(wb)
    token = heads[role]["Authorization"].split(" ", 1)[1]
    before = _row_counts(mt)
    attempts = refusals_404 = 0
    problems = []
    for method, route in _probe_routes(True):
        concrete = _concrete(route, params, token)
        if concrete is None:
            continue
        path, query = concrete
        resp = mt.client.request(method, path, params=query, headers=heads[role])
        attempts += 1
        if resp.status_code == 404:
            refusals_404 += 1
        refused = resp.status_code in OK_REFUSALS or _empty_list(resp)
        if not refused or wb["mark"] in resp.text:
            problems.append(f"{role} {method} {path} -> {resp.status_code} {resp.text[:120]!r}")
    assert attempts > 60, f"probe covered too few routes ({attempts})"
    assert not problems, "Cross-institution leaks:\n" + "\n".join(problems)
    assert refusals_404 > attempts * 0.45, f"only {refusals_404}/{attempts} probes were 404s; probe may be vacuous"
    assert _row_counts(mt) == before, "a probe changed rows in the database"


@pytest.mark.parametrize("role", ["admin", "teacher", "student"])
def test_list_routes_only_show_own_institution(two, role):
    mt, wa, wb, heads = two
    token = heads[role]["Authorization"].split(" ", 1)[1]
    seen_own = 0
    for method, route in _probe_routes(False):
        if method != "GET":
            continue
        path, query = _concrete(route, {}, token)
        resp = mt.client.get(path, params=query, headers=heads[role])
        assert resp.status_code < 500, f"{path} -> {resp.status_code} {resp.text[:200]}"
        assert wb["mark"] not in resp.text, f"{role} GET {path} leaked institution B data"
        if wa["mark"] in resp.text:
            seen_own += 1
    assert seen_own >= 3, "list probe found almost no own-institution data; fixture/probe is vacuous"


def test_instructor_and_user_lookups_cannot_see_other_institution(two):
    mt, wa, wb, heads = two
    admin = heads["admin"]
    assert mt.client.get(f"/users/{wb['student_id']}/", headers=admin).status_code == 404
    emails = {u["email"] for u in mt.client.get("/users/", headers=admin).json()["items"]}
    assert wa["student_email"] in emails and wb["student_email"] not in emails
    found = mt.client.get("/users/", params={"search": "zz-bravo"}, headers=admin).json()
    assert found["total"] == 0


# ── hand-written attacks that need a request body ─────────────────────────────

def _soon():
    return (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()


def test_cannot_reference_other_institutions_objects_in_payloads(two):
    mt, wa, wb, heads = two
    admin, teacher, student = heads["admin"], heads["teacher"], heads["student"]
    c = mt.client
    before = _row_counts(mt)

    cases = [
        # admin creating a course taught by / scheduled in B's resources
        ("POST", "/courses/", admin, {"json": {"name": "X", "instructor_id": wb["teacher_id"], "semester": "Fall", "year": 2026}}),
        ("POST", "/courses/", admin, {"json": {"name": "X", "instructor_id": wa["teacher_id"], "semester": "Fall", "year": 2026,
                                               "schedules": [{"day": "Tue", "room_id": wb["room_id"], "schedule_time": "10:00-11:00"}]}}),
        ("PATCH", f"/courses/{wb['course_id']}/", admin, {"json": {"name": "hijack"}}),
        ("PATCH", f"/courses/{wa['course_id']}/", admin, {"json": {"instructor_id": wb["teacher_id"]}}),
        # enrolment across institutions, both directions
        ("POST", f"/courses/{wb['course_id']}/enroll/{wa['student_id']}/", admin, {}),
        ("POST", f"/courses/{wa['course_id']}/enroll/{wb['student_id']}/", admin, {}),
        ("POST", f"/courses/{wb['course_id']}/self-register/", student, {}),
        # users
        ("PATCH", f"/users/{wb['student_id']}/", admin, {"json": {"role": "Admin"}}),
        ("DELETE", f"/users/{wb['student_id']}/", admin, {}),
        ("POST", f"/users/{wb['teacher_id']}/reset-password/", admin, {}),
        ("POST", f"/users/{wb['teacher_id']}/deactivate/", admin, {}),
        # rooms
        ("PATCH", f"/rooms/{wb['room_id']}/", admin, {"json": {"name": "stolen"}}),
        # assessments
        ("POST", "/assignments/", teacher, {"data": {"course_id": wb["course_id"], "title": "x", "deadline": _soon(), "total_marks": "10"}}),
        ("POST", "/quizzes/", teacher, {"json": {"course_id": wb["course_id"], "title": "x", "deadline": _soon(), "total_marks": 1, "questions": []}}),
        ("PATCH", f"/quizzes/{wb['quiz_id']}/", teacher, {"json": {"title": "hijack"}}),
        ("POST", f"/assignments/submissions/{wb['submission_id']}/grade/", teacher, {"json": {"grade": 10}}),
        ("POST", f"/quizzes/submissions/{wb['quiz_submission_id']}/grade/", teacher, {"json": {"marks": []}}),
        # learning objectives: cross-link A's quiz to B's CLO and the reverse
        ("PUT", f"/quizzes/{wa['quiz_id']}/clos/", teacher, {"json": {"clo_ids": [wb["clo_id"]]}}),
        ("PUT", f"/quizzes/{wb['quiz_id']}/clos/", teacher, {"json": {"clo_ids": [wb["clo_id"]]}}),
        ("PUT", f"/assignments/{wa['assignment_id']}/clos/", teacher, {"json": {"clo_ids": [wb["clo_id"]]}}),
        ("POST", f"/courses/{wb['course_id']}/clos/", teacher, {"json": {"code": "CLO-9", "description": "x"}}),
        # announcements, chat, roadmap, comments
        ("POST", f"/announcements/course/{wb['course_id']}/", teacher, {"json": {"title": "x", "body": "y"}}),
        ("POST", f"/chat/sessions/{wb['course_id']}/", student, {}),
        ("POST", f"/chat/sessions/{wb['course_id']}/{wb['chat_session_id']}/messages/", student, {"json": {"content": "hi"}}),
        ("POST", f"/chatroom/{wb['course_id']}/polls/", teacher, {"json": {"question": "q", "options": ["a", "b"]}}),
        ("POST", f"/courses/{wb['course_id']}/roadmap/bulk/", teacher, {"json": {"weeks": []}}),
        ("POST", f"/uploads/{wb['upload_id']}/comments/", student, {"json": {"content": "x"}}),
        ("PATCH", f"/reviews/admin/{wb['review_id']}/moderate/", admin, {"json": {"action": "approve"}}),
    ]
    problems = []
    for method, path, headers, kwargs in cases:
        resp = c.request(method, path, headers=headers, **kwargs)
        if resp.status_code not in OK_REFUSALS or wb["mark"] in resp.text:
            problems.append(f"{method} {path} -> {resp.status_code} {resp.text[:150]!r}")
    assert not problems, "Cross-institution writes accepted:\n" + "\n".join(problems)
    assert _row_counts(mt) == before, "a cross-institution attempt changed rows"


def test_same_names_are_allowed_in_different_institutions(two):
    """Room names are unique per institution, not globally."""
    mt, wa, wb, heads = two
    ok = mt.client.post("/rooms/", json={"name": f"{wb['mark']}-room"}, headers=heads["admin"])
    assert ok.status_code in (200, 201), ok.text
    dup = mt.client.post("/rooms/", json={"name": f"{wb['mark']}-room"}, headers=heads["admin"])
    assert dup.status_code in (400, 409, 422), dup.text


def test_admin_dashboard_numbers_only_count_own_institution(two):
    mt, wa, wb, heads = two
    r = mt.client.get("/users/", headers=heads["admin"]).json()
    assert r["total"] == 3 and r["active_count"] == 3
    courses = mt.client.get("/courses/", headers=heads["admin"]).json()
    items = courses["items"] if isinstance(courses, dict) else courses
    assert [c["name"] for c in items] == [f"{wa['mark']}-course"]
    audit = mt.client.get("/audit-logs/", headers=heads["admin"]).json()
    text = json.dumps(audit)
    assert wa["mark"] in text and wb["mark"] not in text
