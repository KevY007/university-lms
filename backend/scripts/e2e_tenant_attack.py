"""End-to-end cross-institution attack run over real HTTP.

Creates two institutions through the platform API, fills each with data through the public API,
then tries to read, change, delete and reference institution B's data as institution A (and as an
anonymous caller). Prints PASS/FAIL per check and exits non-zero on any failure.

    python scripts/e2e_tenant_attack.py http://localhost:8012 platform@unilms.local platform

Needs only the standard library (+ `websockets` for the WebSocket check, skipped if missing).
Run it against a THROWAWAY database; it creates institutions named e2e-alpha / e2e-bravo.
"""
import asyncio
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8012"
PLATFORM_EMAIL = sys.argv[2] if len(sys.argv) > 2 else "platform@unilms.local"
PLATFORM_PASSWORD = sys.argv[3] if len(sys.argv) > 3 else "platform"
RUN = uuid.uuid4().hex[:6]
RESULTS = []


def call(method, path, token=None, json_body=None, form=None, files=None, params=None):
    url = BASE + path + (("?" + urllib.parse.urlencode(params)) if params else "")
    headers, data = {}, None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if files is not None:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (form or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (filename, content, ctype) in files.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'.encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        data = b"".join(parts)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif json_body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(json_body).encode()
    elif form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read().decode()
            return r.status, (json.loads(body) if body[:1] in "[{" else body)
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, body


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))


def login(email, password):
    s, b = call("POST", "/auth/login", form={"username": email, "password": password})
    assert s == 200, f"login {email}: {s} {b}"
    return b["access_token"]


def make_institution(platform_token, label):
    s, b = call("POST", "/platform/institutions", platform_token,
                json_body={"name": f"E2E {label} {RUN}", "slug": f"e2e-{label}-{RUN}", "admin": {"email": f"admin@{label}-{RUN}.test", "first_name": label}})
    assert s == 201, (s, b)
    admin_email, temp = b["admin"]["email"], b["admin"]["temp_password"]
    t = login(admin_email, temp)
    s, _ = call("POST", "/auth/change-password", t, json_body={"current_password": temp, "new_password": "Str0ng-pass-1"})
    assert s == 200
    return b["institution"], admin_email, login(admin_email, "Str0ng-pass-1")


def fill(label, admin_token):
    """Teacher, student, room, course, enrolment, assignment, quiz, announcement, chat session."""
    out = {"label": label, "admin": admin_token}
    def user(email, role):
        s, b = call("POST", "/users/", admin_token, json_body={"email": email, "password": "Str0ng-pass-1", "role": role, "first_name": label})
        assert s == 200, (s, b)
        return b["id"]
    out["teacher_id"] = user(f"teacher@{label}-{RUN}.test", "Faculty")
    out["student_id"] = user(f"student@{label}-{RUN}.test", "Student")
    out["teacher"] = login(f"teacher@{label}-{RUN}.test", "Str0ng-pass-1")
    out["student"] = login(f"student@{label}-{RUN}.test", "Str0ng-pass-1")
    s, room = call("POST", "/rooms/", admin_token, json_body={"name": f"Room-{label}-{RUN}"})
    assert s in (200, 201), (s, room)
    out["room_id"] = room["id"]
    s, course = call("POST", "/courses/", admin_token, json_body={
        "name": f"Course {label} {RUN}", "instructor_id": out["teacher_id"], "semester": "Fall", "year": 2026,
        "schedules": [{"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-10:00"}]})
    assert s == 200, (s, course)
    out["course_id"] = course["id"]
    s, _ = call("POST", f"/courses/{course['id']}/enroll/{out['student_id']}/", admin_token)
    assert s == 200
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    s, asg = call("POST", "/assignments/", out["teacher"], form={"course_id": course["id"], "title": f"Assignment {label}", "deadline": deadline, "total_marks": "10"})
    assert s == 200, (s, asg)
    out["assignment_id"] = asg["id"]
    s, quiz = call("POST", "/quizzes/", out["teacher"], json_body={"course_id": course["id"], "title": f"Quiz {label}", "deadline": deadline, "total_marks": 1,
        "questions": [{"question_text": f"Q {label}?", "marks": 1, "options": [{"option_text": "yes", "is_correct": True}, {"option_text": "no", "is_correct": False}]}]})
    assert s == 200, (s, quiz)
    out["quiz_id"] = quiz["id"]
    s, ann = call("POST", f"/announcements/course/{course['id']}/", out["teacher"], json_body={"title": f"News {label}", "body": "hello"})
    assert s == 201, (s, ann)
    out["announcement_id"] = ann["id"]
    s, sess = call("POST", f"/chat/sessions/{course['id']}/", out["student"])
    assert s == 200, (s, sess)
    out["chat_session_id"] = sess["session_id"]
    return out


def main():
    ptoken = login(PLATFORM_EMAIL, PLATFORM_PASSWORD)
    inst_a, _, a_admin = make_institution(ptoken, "alpha")
    inst_b, b_admin_email, b_admin = make_institution(ptoken, "bravo")
    A, B = fill("alpha", a_admin), fill("bravo", b_admin)
    # handwriting verification is a platform-enabled add-on: A and B have it, C (below) does not
    for inst in (inst_a, inst_b):
        s, b = call("PATCH", f"/platform/institutions/{inst['id']}", ptoken, json_body={"addons": ["handwriting_verification"]})
        assert s == 200 and b["addons"] == ["handwriting_verification"], (s, b)
    print(f"\nInstitutions: A={inst_a['id']} B={inst_b['id']}  (run {RUN})\n")

    # A really owns data (sanity), B's data exists
    s, b = call("GET", "/courses/", A["admin"])
    names = json.dumps(b)
    check("A sees its own course", f"Course alpha {RUN}" in names)
    check("A's course list never contains B's course", f"Course bravo {RUN}" not in names)
    for role in ("admin", "teacher", "student"):
        t = A[role]
        for path in ("/courses/", "/users/", "/rooms/", "/audit-logs/", "/announcements/course/%d/" % A["course_id"]):
            s, b = call("GET", path, t)
            leaked = "bravo" in json.dumps(b).lower() and path != "/audit-logs/"
            check(f"{role}: GET {path} contains nothing from B", s < 500 and not leaked, f"{s}")

    # reads of B's objects by id -> 404 for every role
    targets = [("courses", B["course_id"]), ("assignments", B["assignment_id"]), ("quizzes", B["quiz_id"]), ("users", B["student_id"]), ("users", B["teacher_id"]), ("rooms", B["room_id"])]
    for role in ("admin", "teacher", "student"):
        for kind, ident in targets:
            s, b = call("GET", f"/{kind}/{ident}/", A[role])
            check(f"{role}: GET /{kind}/{ident}/ (B's) is 404", s == 404, f"{s} {str(b)[:80]}")
    for path in (f"/courses/{B['course_id']}/students/", f"/courses/{B['course_id']}/analytics/", f"/chatroom/{B['course_id']}/messages/",
                 f"/announcements/course/{B['course_id']}/", f"/audit-logs/course/{B['course_id']}/", f"/quizzes/course/{B['course_id']}/",
                 f"/assignments/course/{B['course_id']}/", f"/course-uploads/course/{B['course_id']}/", f"/courses/{B['course_id']}/clos/",
                 f"/chat/sessions/{B['course_id']}/", f"/chat/sessions/{B['course_id']}/{B['chat_session_id']}/messages/"):
        s, b = call("GET", path, A["admin"])
        check(f"admin: GET {path} is 404", s == 404, f"{s}")

    # writes / deletes / references -> refused and B untouched
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    attacks = [
        ("PATCH course", "PATCH", f"/courses/{B['course_id']}/", A["admin"], {"json_body": {"name": "pwned"}}),
        ("DELETE course", "DELETE", f"/courses/{B['course_id']}/", A["admin"], {}),
        ("enrol A student into B course", "POST", f"/courses/{B['course_id']}/enroll/{A['student_id']}/", A["admin"], {}),
        ("enrol B student into A course", "POST", f"/courses/{A['course_id']}/enroll/{B['student_id']}/", A["admin"], {}),
        ("self-register into B course", "POST", f"/courses/{B['course_id']}/self-register/", A["student"], {}),
        ("make B user admin", "PATCH", f"/users/{B['student_id']}/", A["admin"], {"json_body": {"role": "Admin"}}),
        ("reset B user's password", "POST", f"/users/{B['teacher_id']}/reset-password/", A["admin"], {}),
        ("delete B user", "DELETE", f"/users/{B['student_id']}/", A["admin"], {}),
        ("rename B room", "PATCH", f"/rooms/{B['room_id']}/", A["admin"], {"json_body": {"name": "pwned"}}),
        ("create course with B teacher", "POST", "/courses/", A["admin"], {"json_body": {"name": "X", "instructor_id": B["teacher_id"], "semester": "Fall", "year": 2026}}),
        ("create course in B room", "POST", "/courses/", A["admin"], {"json_body": {"name": "X", "instructor_id": A["teacher_id"], "semester": "Fall", "year": 2026, "schedules": [{"day": "Tue", "room_id": B["room_id"], "schedule_time": "10:00-11:00"}]}}),
        ("assignment in B course", "POST", "/assignments/", A["teacher"], {"form": {"course_id": B["course_id"], "title": "x", "deadline": deadline, "total_marks": "1"}}),
        ("quiz in B course", "POST", "/quizzes/", A["teacher"], {"json_body": {"course_id": B["course_id"], "title": "x", "deadline": deadline, "total_marks": 1, "questions": []}}),
        ("announce in B course", "POST", f"/announcements/course/{B['course_id']}/", A["teacher"], {"json_body": {"title": "x", "body": "y"}}),
        ("delete B announcement", "DELETE", f"/announcements/{B['announcement_id']}/", A["teacher"], {}),
        ("publish B quiz", "POST", f"/quizzes/{B['quiz_id']}/publish/", A["teacher"], {}),
        ("delete B assignment", "DELETE", f"/assignments/{B['assignment_id']}/", A["teacher"], {}),
        ("chat in B course", "POST", f"/chat/sessions/{B['course_id']}/", A["student"], {}),
        ("message B chat session", "POST", f"/chat/sessions/{B['course_id']}/{B['chat_session_id']}/messages/", A["student"], {"json_body": {"content": "hi"}}),
        ("upload into B course", "POST", "/course-uploads/", A["teacher"], {"form": {"course_id": B["course_id"], "access_role": "Student"}}),
        ("grab B's files", "GET", "/api/files/course_uploads/anything.pdf", None, {}),
        ("anonymous list users", "GET", "/users/", None, {}),
        ("A admin on platform console", "GET", "/platform/institutions", A["admin"], {}),
        ("A admin suspends B", "POST", f"/platform/institutions/{inst_b['id']}/suspend", A["admin"], {"json_body": {}}),
        ("A admin enters B", "POST", f"/platform/institutions/{inst_b['id']}/enter", A["admin"], {}),
    ]
    for name, method, path, token, kw in attacks:
        s, b = call(method, path, token, **kw)
        check(f"refused: {name}", s in (400, 401, 403, 404, 405, 409, 415, 422), f"{s} {str(b)[:90]}")

    # B is intact after all of that
    s, b = call("GET", f"/courses/{B['course_id']}/", B["admin"])
    check("B's course still exists and is unchanged", s == 200 and b["name"] == f"Course bravo {RUN}", f"{s}")
    s, b = call("GET", f"/users/{B['student_id']}/", B["admin"])
    check("B's student still exists with role Student", s == 200 and b["role"] == "Student", f"{s}")
    s, b = call("GET", "/users/", B["admin"], params={"size": 50})
    check("B's user list intact (3 members)", s == 200 and b["total"] == 3, f"{s} {b}")
    s, b = call("GET", f"/announcements/course/{B['course_id']}/", B["teacher"])
    check("B's announcement still there", s == 200 and len(b) == 1, f"{s}")
    s, b = call("POST", "/auth/login", form={"username": f"teacher@bravo-{RUN}.test", "password": "Str0ng-pass-1"})
    check("B's teacher password unchanged (login still works)", s == 200)

    # token / suspension behaviours
    s, b = call("POST", f"/platform/institutions/{inst_b['id']}/suspend", ptoken, json_body={"reason": "e2e"})
    check("platform admin can suspend B", s == 200)
    s, _ = call("GET", "/courses/", B["admin"])
    check("B's live token is refused while suspended", s == 403, f"{s}")
    s, _ = call("GET", "/courses/", A["admin"])
    check("A is unaffected by B's suspension", s == 200)
    s, _ = call("POST", f"/platform/institutions/{inst_b['id']}/reactivate", ptoken)
    s, _ = call("GET", "/courses/", B["admin"])
    check("B works again after reactivation", s == 200)

    # support access is scoped and audited
    s, b = call("POST", f"/platform/institutions/{inst_a['id']}/enter", ptoken)
    acting = b["access_token"]
    s, users = call("GET", "/users/", acting, params={"size": 50})
    emails = json.dumps(users)
    check("entering A shows only A's people", s == 200 and "alpha" in emails and "bravo" not in emails)
    s, _ = call("GET", f"/courses/{B['course_id']}/", acting)
    check("an entered session cannot see B's course", s == 404, f"{s}")
    s, logs = call("GET", "/platform/audit-logs", ptoken, params={"action": "ENTER"})
    check("platform audit log records the ENTER", s == 200 and logs["total"] >= 1)

    # ── analytics, search, notifications, meeting links ──────────────────────
    for role in ("admin", "teacher"):
        st, _ = call("GET", f"/insights/course/{B['course_id']}", A[role])
        check(f"{role}: GET /insights/course/<B's course> is 404", st == 404, f"{st}")
    st, b = call("GET", "/insights/institution", A["admin"])
    check("A's institution insights work and contain nothing of B's", st == 200 and "bravo" not in json.dumps(b).lower() and b["headline"]["active_courses"] == 1, f"{st}")
    for role in ("teacher", "student"):
        st, _ = call("GET", "/insights/institution", A[role])
        check(f"{role}: institution insights refused", st == 403, f"{st}")
    st, b = call("GET", "/insights/me", A["student"])
    check("A's student progress contains nothing of B's", st == 200 and "bravo" not in json.dumps(b).lower(), f"{st}")
    st, _ = call("GET", "/insights/me", A["teacher"])
    check("teacher: student progress refused", st == 403, f"{st}")
    for role in ("admin", "teacher", "student"):
        st, b = call("GET", "/search", A[role], params={"q": "bravo"})
        check(f"{role}: searching B's name finds nothing", st == 200 and b["results"] == [], f"{st} {str(b)[:80]}")
        st, b = call("GET", "/search", A[role], params={"q": f"{RUN}"})
        check(f"{role}: searching a shared run id returns only A", st == 200 and "bravo" not in json.dumps(b).lower(), f"{st}")
        st, b = call("GET", "/notifications", A[role], params={"limit": 100})
        check(f"{role}: notifications contain nothing of B's", st == 200 and "bravo" not in json.dumps(b).lower(), f"{st}")
        st, b = call("GET", "/notifications/unread-count", A[role])
        check(f"{role}: unread count works", st == 200 and isinstance(b.get("unread"), int), f"{st}")
    st, b = call("POST", "/notifications/seen", A["student"])
    check("marking notifications seen works", st == 200 and b["unread"] == 0, f"{st}")
    for role in ("admin", "teacher", "student"):
        st, _ = call("PUT", f"/courses/{B['course_id']}/meeting-link/", A[role], json_body={"meeting_url": "https://meet.jit.si/attack"})
        check(f"{role}: cannot set the meeting link of B's course (404)", st == 404, f"{st}")
    st, b = call("PUT", f"/courses/{A['course_id']}/meeting-link/", A["teacher"], json_body={"meeting_url": "https://meet.jit.si/alpha-room"})
    check("A's teacher sets A's meeting link", st == 200 and b["meeting_url"] == "https://meet.jit.si/alpha-room", f"{st}")
    st, b = call("GET", f"/courses/{A['course_id']}/", A["student"])
    check("A's enrolled student sees the link", st == 200 and b.get("meeting_url") == "https://meet.jit.si/alpha-room", f"{st}")
    st, b = call("GET", f"/courses/{A['course_id']}/", B["student"])
    check("B's student cannot read A's course at all (404)", st == 404, f"{st}")
    st, b = call("PUT", f"/courses/{A['course_id']}/meeting-link/", A["student"], json_body={"meeting_url": "https://meet.jit.si/x"})
    check("a student cannot set a meeting link (403)", st == 403, f"{st}")
    st, b = call("PUT", f"/courses/{A['course_id']}/meeting-link/", A["teacher"], json_body={"meeting_url": "javascript:alert(1)"})
    check("an unsafe meeting link is refused (422)", st == 422, f"{st}")

    # ── handwriting verification add-on (per-institution) ────────────────────
    inst_c, _, c_admin = make_institution(ptoken, "charlie")
    C = fill("charlie", c_admin)
    for role in ("admin", "teacher", "student"):
        st, b = call("GET", "/forensics/enrollment-status/", C[role])
        check(f"{role}: institution without the add-on gets 403 on /forensics", st == 403 and "isn't enabled" in json.dumps(b), f"{st} {str(b)[:80]}")
    st, b = call("GET", "/forensics-settings/", C["teacher"])
    check("institution without the add-on gets 403 on /forensics-settings", st == 403, f"{st}")
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    st, b = call("POST", "/assignments/", C["teacher"], form={"course_id": C["course_id"], "title": "hw", "deadline": deadline, "total_marks": "10", "requires_handwriting": "true"})
    check("requires_handwriting can't be turned on without the add-on (403)", st == 403, f"{st} {str(b)[:80]}")
    for who in ("admin", "teacher"):
        st, b = call("PATCH", "/institution", A[who] if who == "admin" else A["teacher"], json_body={"addons": []})
        check(f"{who}: cannot change add-ons ({'403' if who == 'admin' else '403 role'})", st == 403, f"{st}")
    st, b = call("PATCH", "/institution/settings", A["admin"], json_body={"addons": []})
    check("admin: cannot change add-ons through settings either (403)", st == 403, f"{st}")
    st, b = call("GET", "/users/me/", A["student"])
    check("members can read their institution's add-ons", st == 200 and b["institution"]["addons"] == ["handwriting_verification"], f"{st}")
    st, b = call("GET", "/public/institutions/" + inst_a["slug"])
    check("public branding does not expose add-ons", st == 200 and "addons" not in b, f"{st}")
    st, _ = call("GET", "/forensics/enrollment-status/", ptoken)
    check("platform admin cannot use /forensics", st in (401, 403), f"{st}")

    sample_a = None
    try:
        import io
        sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "tests"))
        from handwriting_fixtures import page_bytes  # type: ignore
        st, b = call("POST", "/forensics/enroll/baseline-sample/", A["student"], form={"sample_number": "1"},
                     files={"file": ("a.jpg", page_bytes("ada", 1), "image/jpeg")})
        check("A's student enrols a baseline sample", st == 200 and b.get("status") == "accepted", f"{st} {str(b)[:100]}")
        st, b = call("GET", "/forensics/enrollment-status/", A["student"])
        sample_a = b["samples"][0]["id"] if st == 200 and b.get("samples") else None
        check("A's enrolment status lists the sample", sample_a is not None, f"{st}")
        st, b = call("GET", "/forensics/enrollment-status/", B["student"])
        check("B's student sees none of A's samples", st == 200 and b["total_samples"] == 0, f"{st}")
    except ImportError:
        print("SKIP  baseline enrolment checks (tests/handwriting_fixtures.py or PIL not available)")
    if sample_a is not None:
        for role in ("admin", "teacher", "student"):
            for method, path in (("GET", f"/forensics/baseline-sample/{sample_a}/image/"), ("POST", f"/forensics/baseline-sample/{sample_a}/approve/"),
                                 ("DELETE", f"/forensics/baseline-sample/{sample_a}/")):
                st, b = call(method, path, B[role])
                check(f"B {role}: {method} A's baseline sample is 404", st == 404, f"{st}")
    for role in ("admin", "teacher"):
        for method, path in (("GET", f"/forensics/enrollment-status/{A['student_id']}/"), ("GET", f"/forensics/statistics/course/{A['course_id']}/"),
                             ("GET", f"/forensics/flagged-submissions/course/{A['course_id']}/"), ("POST", f"/forensics/analyze-assignment/{A['assignment_id']}/")):
            st, b = call(method, path, B[role])
            check(f"B {role}: {method} {path.split('/')[2]} of A is 404", st == 404, f"{st}")
    st, b = call("PUT", "/forensics-settings/", B["admin"], json_body={"min_baseline_samples": 5})
    check("B's admin changes B's forensics settings", st == 200 and b["min_baseline_samples"] == 5, f"{st}")
    st, b = call("GET", "/forensics-settings/", A["teacher"])
    check("...which leaves A's settings at the defaults", st == 200 and b["min_baseline_samples"] == 3, f"{st}")

    # deletion
    s, _ = call("POST", f"/platform/institutions/{inst_b['id']}/suspend", ptoken, json_body={})
    s, b = call("DELETE", f"/platform/institutions/{inst_b['id']}", ptoken, json_body={"confirm_slug": inst_b["slug"]})
    check("platform admin can delete a suspended institution", s == 200, f"{s} {b}")
    s, _ = call("POST", "/auth/login", form={"username": b_admin_email, "password": "Str0ng-pass-1"})
    check("deleted institution's admin can no longer log in", s == 401)
    s, b = call("GET", f"/courses/{A['course_id']}/", A["admin"])
    check("A is intact after B's deletion", s == 200)

    # websocket
    try:
        import websockets  # type: ignore

        async def ws_try(token, course_id):
            url = BASE.replace("http", "ws", 1) + f"/chatroom/{course_id}/ws?token={token}"
            try:
                async with websockets.connect(url, open_timeout=10) as ws:
                    msg = await asyncio.wait_for(ws.recv(), 5)
                    return "connected:" + msg[:40]
            except Exception as e:  # closed / rejected
                return "refused:" + type(e).__name__
        mine = asyncio.run(ws_try(A["student"], A["course_id"]))
        check("A's student can join A's chatroom", mine.startswith("connected"), mine)
    except ImportError:
        print("SKIP  websocket checks (websockets not installed)")

    failed = RESULTS.count(False)
    print(f"\n{len(RESULTS) - failed}/{len(RESULTS)} checks passed" + ("" if not failed else f"  ({failed} FAILED)"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
