"""Membership rules INSIDE one institution.

One institution, two teachers (A teaches Biology, B teaches History), students S1 and S3 in Biology,
S2 in History, and an admin. Cross-institution isolation is covered by the tenant tests; this module
checks that people of the *same* institution only reach the courses they belong to, and that a
student's files, submissions and handwriting baselines stay private to them and their teachers.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.addons import HANDWRITING_VERIFICATION


@pytest.fixture
def ca(mt, tmp_path, monkeypatch):
    from app.core import storage as storage_module
    from app.models.announcement import Announcement
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.chatroom import ChatRoomMessage
    from app.models.course import Course
    from app.models.course_objective import CourseObjective
    from app.models.course_upload import CourseUpload
    from app.models.handwriting_forensics import HandwritingBaselineSample
    from app.models.institution import Institution
    from app.models.media_comment import MediaComment
    from app.models.quiz import Quiz, QuizOption, QuizQuestion
    from app.models.registered_course import RegisteredCourse
    from app.models.semester_config import SemesterConfig
    from app.models.weekly_roadmap import WeeklyRoadmap

    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    inst = mt.new_institution("Alpha", "alpha")
    db = mt.Session()
    db.query(Institution).filter(Institution.id == inst).update({"addons": [HANDWRITING_VERIFICATION]})
    db.commit()
    db.close()

    w = {"inst": inst}
    for name, role in (("admin", "ADMIN"), ("ta", "FACULTY"), ("tb", "FACULTY"), ("s1", "STUDENT"), ("s2", "STUDENT"), ("s3", "STUDENT")):
        w[f"{name}_email"] = f"{name}@ca.test"
        w[f"{name}_id"] = mt.add_user(inst, w[f"{name}_email"], role)

    db = mt.tenant_db(inst)
    now = datetime.now(timezone.utc)
    soon = now + timedelta(days=7)
    db.add(SemesterConfig(current_semester="Fall", current_year=2026))
    c1 = Course(name="Biology", instructor_id=w["ta_id"], semester="Fall", year=2026, max_seats=30)
    c2 = Course(name="History", instructor_id=w["tb_id"], semester="Fall", year=2026, max_seats=30)
    db.add_all([c1, c2])
    db.flush()
    db.add_all([
        RegisteredCourse(user_id=w["s1_id"], course_id=c1.id),
        RegisteredCourse(user_id=w["s3_id"], course_id=c1.id),
        RegisteredCourse(user_id=w["s2_id"], course_id=c2.id),
    ])

    def upload(course, uploader, name, **kw):
        up = CourseUpload(course_id=course.id, uploader_id=uploader, name=name, location="pending", **kw)
        db.add(up)
        db.flush()
        up.location = f"data/i{inst}/course_uploads/{course.id}/{up.id}.txt"
        path = tmp_path / up.location
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content of {name}")
        return up

    material = upload(c1, w["ta_id"], "photosynthesis-notes.txt", is_course_material=True)
    staff_only = upload(c1, w["ta_id"], "answer-key.txt", access_role="Faculty")
    s1_file = upload(c1, w["s1_id"], "s1-essay.txt")
    s3_file = upload(c1, w["s3_id"], "s3-essay.txt")
    chat_file = upload(c1, w["s1_id"], "s1-chat-photo.txt")
    s2_file = upload(c2, w["s2_id"], "s2-essay.txt")
    h_material = upload(c2, w["tb_id"], "revolutions.txt", is_course_material=True)

    a1 = Assignment(course_id=c1.id, created_by_id=w["ta_id"], title="Essay", deadline=soon, status="published", total_marks=10)
    a1_draft = Assignment(course_id=c1.id, created_by_id=w["ta_id"], title="Secret draft essay", deadline=soon, status="draft", total_marks=10)
    a2 = Assignment(course_id=c2.id, created_by_id=w["tb_id"], title="History essay", deadline=soon, status="published", total_marks=10)
    db.add_all([a1, a1_draft, a2])
    db.flush()
    sub1 = AssignmentSubmission(assignment_id=a1.id, student_id=w["s1_id"], upload_id=s1_file.id, submission_time=now)
    sub3 = AssignmentSubmission(assignment_id=a1.id, student_id=w["s3_id"], upload_id=s3_file.id, submission_time=now)
    sub2 = AssignmentSubmission(assignment_id=a2.id, student_id=w["s2_id"], upload_id=s2_file.id, submission_time=now)
    db.add_all([sub1, sub3, sub2])

    q1 = Quiz(course_id=c1.id, created_by_id=w["ta_id"], title="Cells quiz", deadline=soon, status="published")
    q1d = Quiz(course_id=c1.id, created_by_id=w["ta_id"], title="Hidden draft quiz", deadline=soon, status="draft")
    q2 = Quiz(course_id=c2.id, created_by_id=w["tb_id"], title="Dates quiz", deadline=soon, status="published")
    db.add_all([q1, q1d, q2])
    db.flush()
    for quiz in (q1, q1d, q2):
        q = QuizQuestion(quiz_id=quiz.id, question_text=f"{quiz.title} question")
        db.add(q)
        db.flush()
        db.add(QuizOption(question_id=q.id, option_text="right", is_correct=True))
        db.add(QuizOption(question_id=q.id, option_text="wrong", is_correct=False))

    clo = CourseObjective(course_id=c1.id, code="CLO-1", description="Explain photosynthesis")
    week = WeeklyRoadmap(course_id=c1.id, week_number=1, topic="Cells")
    ann = Announcement(course_id=c1.id, author_id=w["ta_id"], title="Photosynthesis lab moved", body="Bring goggles")
    db.add_all([clo, week, ann])
    db.add(ChatRoomMessage(course_id=c1.id, sender_id=w["s1_id"], sender_email=w["s1_email"], sender_role="Student",
                           content=chat_file.name, message_type="file", upload_id=chat_file.id))
    comment = MediaComment(upload_id=material.id, author_id=w["s1_id"], content="great notes")
    db.add(comment)
    sample = HandwritingBaselineSample(
        student_id=w["s1_id"], sample_number=1, quality_score=80, preprocessing_status="completed", is_approved=True,
        embedding_vector_json=json.dumps({"original_path": f"i{inst}/handwriting_baselines/{w['s1_id']}/sample_1.png"}),
    )
    db.add(sample)
    db.commit()

    key = f"i{inst}/handwriting_baselines/{w['s1_id']}/sample_1.png"
    (tmp_path / key).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / key).write_bytes(b"\x89PNG baseline")

    w.update(
        c1=c1.id, c2=c2.id, material=material.id, staff_only=staff_only.id, s1_file=s1_file.id, s3_file=s3_file.id,
        chat_file=chat_file.id, s2_file=s2_file.id, h_material=h_material.id,
        material_loc=material.location, s1_loc=s1_file.location, s3_loc=s3_file.location, chat_loc=chat_file.location,
        a1=a1.id, a1_draft=a1_draft.id, a2=a2.id, sub1=sub1.id, sub3=sub3.id, sub2=sub2.id,
        q1=q1.id, q1d=q1d.id, q2=q2.id, clo=clo.id, week=week.id, ann=ann.id, comment=comment.id,
        sample=sample.id, baseline_key=key,
    )
    db.close()

    tokens = {}

    def h(who):
        if who not in tokens:
            tokens[who] = mt.login(w[f"{who}_email"])
        return tokens[who]

    w["h"] = h
    w["mt"] = mt
    w["client"] = mt.client
    w["token"] = lambda who: h(who)["Authorization"].split(" ", 1)[1]
    return w


def codes(ca, method, path, whos, **kw):
    """{who: status} for the same request made by several people."""
    return {who: getattr(ca["client"], method)(path, headers=ca["h"](who), **kw).status_code for who in whos}


# ── chatroom: REST ─────────────────────────────────────────────────────────────

def test_chatroom_rest_is_limited_to_the_course(ca):
    c1 = ca["c1"]
    for path in (f"/chatroom/{c1}/messages/", f"/chatroom/{c1}/polls/", f"/chatroom/{c1}/online/"):
        got = codes(ca, "get", path, ["admin", "ta", "s1", "s3", "tb", "s2"])
        assert got == {"admin": 200, "ta": 200, "s1": 200, "s3": 200, "tb": 403, "s2": 403}, (path, got)


def test_other_teacher_cannot_moderate_a_foreign_chatroom(ca):
    c1 = ca["c1"]
    r = ca["client"].post(f"/chatroom/{c1}/polls/", headers=ca["h"]("tb"), json={"question": "x?", "options": ["a", "b"]})
    assert r.status_code == 403
    r = ca["client"].patch(f"/chatroom/{c1}/messages/1/pin/", headers=ca["h"]("tb"))
    assert r.status_code == 403
    r = ca["client"].delete(f"/chatroom/{c1}/messages/1/", headers=ca["h"]("tb"))
    assert r.status_code == 403


def test_chatroom_summary_lists_only_own_courses(ca):
    for who, expected in (("ta", {ca["c1"]}), ("tb", {ca["c2"]}), ("s1", {ca["c1"]}), ("s2", {ca["c2"]})):
        rooms = ca["client"].get("/chatroom/summary/", headers=ca["h"](who)).json()
        assert {r["course_id"] for r in rooms} == expected, who
    assert {r["course_id"] for r in ca["client"].get("/chatroom/summary/", headers=ca["h"]("admin")).json()} == {ca["c1"], ca["c2"]}


# ── chatroom: WebSocket ────────────────────────────────────────────────────────

def test_chatroom_websocket_membership(ca):
    c1 = ca["c1"]
    for who in ("ta", "s1", "admin"):
        with ca["client"].websocket_connect(f"/chatroom/{c1}/ws?token={ca['token'](who)}") as ws:
            assert json.loads(ws.receive_text())["type"] == "room_info"
    for who in ("tb", "s2"):
        with pytest.raises(WebSocketDisconnect):
            with ca["client"].websocket_connect(f"/chatroom/{c1}/ws?token={ca['token'](who)}") as ws:
                ws.receive_text()


def test_websocket_file_frame_only_accepts_the_senders_own_course_files(ca):
    c1 = ca["c1"]
    with ca["client"].websocket_connect(f"/chatroom/{c1}/ws?token={ca['token']('s1')}") as ws:
        ws.receive_text()  # room_info
        # someone else's submission, a file of another course: refused
        for foreign in (ca["s3_file"], ca["h_material"]):
            ws.send_text(json.dumps({"type": "file", "upload_id": foreign}))
            frame = json.loads(ws.receive_text())
            assert frame["type"] == "error"
        # their own file is shared
        ws.send_text(json.dumps({"type": "file", "upload_id": ca["s1_file"]}))
        frame = json.loads(ws.receive_text())
        assert frame["type"] == "message" and frame["data"]["upload_id"] == ca["s1_file"]


# ── uploads and stored files ───────────────────────────────────────────────────

def _names(resp):
    return {u["name"] for u in resp.json()}


def test_upload_listing_requires_membership_and_hides_other_students_work(ca):
    c1 = ca["c1"]
    got = codes(ca, "get", f"/course-uploads/course/{c1}/", ["admin", "ta", "s1", "s3", "tb", "s2"])
    assert got == {"admin": 200, "ta": 200, "s1": 200, "s3": 200, "tb": 403, "s2": 403}

    s1_sees = _names(ca["client"].get(f"/course-uploads/course/{c1}/", headers=ca["h"]("s1")))
    assert {"photosynthesis-notes.txt", "s1-essay.txt", "s1-chat-photo.txt"} <= s1_sees
    assert "s3-essay.txt" not in s1_sees and "answer-key.txt" not in s1_sees
    ta_sees = _names(ca["client"].get(f"/course-uploads/course/{c1}/", headers=ca["h"]("ta")))
    assert {"s1-essay.txt", "s3-essay.txt", "answer-key.txt"} <= ta_sees

    # a classmate does see the chat attachment, never the other student's submission
    s3_sees = _names(ca["client"].get(f"/course-uploads/course/{c1}/", headers=ca["h"]("s3")))
    assert "s1-chat-photo.txt" in s3_sees and "s1-essay.txt" not in s3_sees


def test_materials_list_needs_membership(ca):
    got = codes(ca, "get", f"/course-uploads/course/{ca['c1']}/materials/", ["admin", "ta", "s1", "tb", "s2"])
    assert got == {"admin": 200, "ta": 200, "s1": 200, "tb": 403, "s2": 403}


def test_upload_download_stream_and_detail_rules(ca):
    for route in ("download/", "stream/", ""):
        def call(who, upload):
            path = f"/course-uploads/{upload}/{route}"
            if route == "stream/":
                return ca["client"].get(path, params={"token": ca["token"](who)}).status_code
            return ca["client"].get(path, headers=ca["h"](who)).status_code

        # course material: members only
        assert [call(w, ca["material"]) for w in ("admin", "ta", "s1", "tb", "s2")] == [200, 200, 200, 403, 403], route
        # another student's submission: that student, the course's teacher and admin only
        assert [call(w, ca["s3_file"]) for w in ("s3", "ta", "admin", "s1", "tb", "s2")] == [200, 200, 200, 403, 403, 403], route
        # staff-only file hidden from students
        assert [call(w, ca["staff_only"]) for w in ("ta", "s1", "tb")] == [200, 403, 403], route


def test_non_material_uploads_need_real_membership(ca):
    def post(who, course):
        return ca["client"].post(
            "/course-uploads/", headers=ca["h"](who),
            data={"course_id": course, "access_role": "Student", "is_course_material": "false"},
            files={"file": ("a.txt", b"x", "text/plain")},
        ).status_code

    assert post("s1", ca["c1"]) == 200 and post("ta", ca["c1"]) == 200 and post("admin", ca["c1"]) == 200
    assert post("tb", ca["c1"]) == 403      # another teacher used to be allowed to attach files
    assert post("s2", ca["c1"]) == 403
    assert post("tb", ca["c2"]) == 200


def test_api_files_route_applies_course_and_student_rules(ca):
    client = ca["client"]

    def get(who, key):
        return client.get(f"/api/files/{key}", headers=ca["h"](who)).status_code

    assert [get(w, ca["material_loc"]) for w in ("admin", "ta", "s1", "tb", "s2")] == [200, 200, 200, 404, 404]
    assert [get(w, ca["s3_loc"]) for w in ("s3", "ta", "admin", "s1", "tb", "s2")] == [200, 200, 200, 404, 404, 404]
    assert get("s3", ca["chat_loc"]) == 200            # chat attachments are shared with the room
    assert get("s2", ca["chat_loc"]) == 404
    # handwriting baseline: the student, their teacher, an admin
    assert [get(w, ca["baseline_key"]) for w in ("s1", "ta", "admin", "s3", "tb", "s2")] == [200, 200, 200, 404, 404, 404]
    # an unrecorded key inside the institution is admin-only
    assert get("s1", f"i{ca['inst']}/mystery/file.bin") == 404


# ── assignments, quizzes, submissions, grading ─────────────────────────────────

def test_assignment_and_quiz_reads_require_membership(ca):
    c1, a1, q1 = ca["c1"], ca["a1"], ca["q1"]
    who = ["admin", "ta", "s1", "tb", "s2"]
    expected = {"admin": 200, "ta": 200, "s1": 200, "tb": 403, "s2": 403}
    for path in (f"/assignments/course/{c1}/", f"/assignments/{a1}/", f"/quizzes/course/{c1}/", f"/quizzes/{q1}/"):
        assert codes(ca, "get", path, who) == expected, path


def test_other_teacher_cannot_read_quiz_answers(ca):
    r = ca["client"].get(f"/quizzes/{ca['q1']}/", params={"include_correct_answers": "true"}, headers=ca["h"]("tb"))
    assert r.status_code == 403
    r = ca["client"].get(f"/quizzes/{ca['q1']}/", params={"include_correct_answers": "true"}, headers=ca["h"]("ta"))
    assert r.status_code == 200
    assert any(o["is_correct"] for q in r.json()["questions"] for o in q["options"])


def test_drafts_stay_hidden_from_students(ca):
    client = ca["client"]
    titles = lambda who: {a["title"] for a in client.get(f"/assignments/course/{ca['c1']}/", headers=ca["h"](who)).json()}
    assert "Secret draft essay" in titles("ta") and "Secret draft essay" not in titles("s1")
    assert client.get(f"/assignments/{ca['a1_draft']}/", headers=ca["h"]("s1")).status_code == 404
    assert client.get(f"/quizzes/{ca['q1d']}/", headers=ca["h"]("s1")).status_code == 404
    assert client.post("/assignments/submissions/", headers=ca["h"]("s1"), json={"assignment_id": ca["a1_draft"], "upload_id": ca["s1_file"]}).status_code == 404


def test_teachers_cannot_manage_each_others_assessments(ca):
    client, tb = ca["client"], ca["h"]("tb")
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    r = client.post("/assignments/", headers=tb, data={"course_id": ca["c1"], "title": "x", "deadline": deadline, "total_marks": "5"})
    assert r.status_code == 403
    r = client.post("/quizzes/", headers=tb, json={"course_id": ca["c1"], "title": "x", "deadline": deadline, "questions": []})
    assert r.status_code == 403
    assert client.post(f"/assignments/{ca['a1']}/unpublish/", headers=tb).status_code == 403
    assert client.post(f"/assignments/{ca['a1_draft']}/publish/", headers=tb).status_code == 403
    assert client.post(f"/quizzes/{ca['q1d']}/publish/", headers=tb).status_code == 403
    assert client.patch(f"/assignments/{ca['a1']}/", headers=tb, data={"title": "hijacked"}).status_code == 403
    assert client.delete(f"/assignments/{ca['a1']}/", headers=tb).status_code == 403
    assert client.delete(f"/quizzes/{ca['q1']}/", headers=tb).status_code == 403
    assert client.get(f"/assignments/submissions/assignment/{ca['a1']}/", headers=tb).status_code == 403
    assert client.get(f"/quizzes/submissions/quiz/{ca['q1']}/", headers=tb).status_code == 403
    assert client.post(f"/assignments/submissions/{ca['sub1']}/grade/", headers=tb, json={"grade": 5}).status_code == 403
    assert client.get(f"/assignments/submissions/{ca['sub1']}/", headers=tb).status_code == 403
    assert client.get(f"/courses/{ca['c1']}/gradebook/", headers=tb).status_code == 403
    assert client.get(f"/courses/{ca['c1']}/students/", headers=tb).status_code == 403
    # the owner can
    assert client.post(f"/assignments/submissions/{ca['sub1']}/grade/", headers=ca["h"]("ta"), json={"grade": 5}).status_code == 200


def test_students_only_read_their_own_submissions(ca):
    client, s1 = ca["client"], ca["h"]("s1")
    assert client.get(f"/assignments/submissions/{ca['sub1']}/", headers=s1).status_code == 200
    assert client.get(f"/assignments/submissions/{ca['sub3']}/", headers=s1).status_code == 403
    assert client.get(f"/assignments/submissions/assignment/{ca['a1']}/student/{ca['s3_id']}/", headers=s1).status_code == 403
    assert client.delete(f"/assignments/submissions/{ca['sub3']}/", headers=s1).status_code == 403
    assert client.get(f"/assignments/submissions/assignment/{ca['a1']}/", headers=s1).status_code == 403
    assert client.post(f"/assignments/submissions/{ca['sub1']}/grade/", headers=s1, json={"grade": 10}).status_code == 403
    # a submission can only point at the student's own file (otherwise the extracted text would reveal a classmate's essay)
    assert client.post("/assignments/submissions/", headers=ca["h"]("s3"), json={"assignment_id": ca["a1"], "upload_id": ca["s1_file"]}).status_code == 404
    # a student of another course cannot submit here, nor read
    assert client.post("/assignments/submissions/", headers=ca["h"]("s2"), json={"assignment_id": ca["a1"], "upload_id": ca["s2_file"]}).status_code == 403
    assert client.get(f"/assignments/submissions/{ca['sub1']}/", headers=ca["h"]("s2")).status_code == 403


# ── learning objectives, roadmap, comments ─────────────────────────────────────

def test_objectives_and_roadmap_reads_require_membership(ca):
    c1 = ca["c1"]
    who = ["admin", "ta", "s1", "tb", "s2"]
    expected = {"admin": 200, "ta": 200, "s1": 200, "tb": 403, "s2": 403}
    for path in (f"/courses/{c1}/clos/", f"/courses/{c1}/roadmap/", f"/courses/{c1}/clos/attainment/"):
        assert codes(ca, "get", path, who) == expected, path
    for path in (f"/quizzes/{ca['q1']}/clos/", f"/assignments/{ca['a1']}/clos/"):
        assert codes(ca, "get", path, who) == expected, path


def test_students_and_other_teachers_cannot_edit_objectives_or_roadmap(ca):
    client = ca["client"]
    for who in ("s1", "s2", "tb"):
        h = ca["h"](who)
        assert client.post(f"/courses/{ca['c1']}/clos/", headers=h, json={"code": "X", "description": "x", "weight": 1}).status_code == 403, who
        assert client.patch(f"/clos/{ca['clo']}/", headers=h, json={"description": "hacked"}).status_code == 403, who
        assert client.delete(f"/clos/{ca['clo']}/", headers=h).status_code == 403, who
        assert client.put(f"/quizzes/{ca['q1']}/clos/", headers=h, json={"clo_ids": [ca["clo"]]}).status_code == 403, who
        assert client.put(f"/assignments/{ca['a1']}/clos/", headers=h, json={"clo_ids": []}).status_code == 403, who
        assert client.patch(f"/courses/{ca['c1']}/roadmap/{ca['week']}/", headers=h, json={"topic": "x"}).status_code == 403, who
        assert client.post(f"/courses/{ca['c1']}/parse-outline/", headers=h, data={"text": "Week 1: x"}).status_code == 403, who
    # the owner still can
    assert client.patch(f"/clos/{ca['clo']}/", headers=ca["h"]("ta"), json={"description": "Updated"}).status_code == 200


def test_media_comments_follow_the_files_visibility(ca):
    client, up, cm = ca["client"], ca["material"], ca["comment"]
    assert codes(ca, "get", f"/uploads/{up}/comments/", ["admin", "ta", "s1", "tb", "s2"]) == {
        "admin": 200, "ta": 200, "s1": 200, "tb": 404, "s2": 404}
    for who in ("tb", "s2"):
        h = ca["h"](who)
        assert client.post(f"/uploads/{up}/comments/", headers=h, json={"content": "hi"}).status_code == 404
        assert client.post(f"/comments/{cm}/like/", headers=h).status_code == 404
        assert client.post(f"/comments/{cm}/report/", headers=h, json={"reason": "spam"}).status_code == 404
        assert client.delete(f"/comments/{cm}/", headers=h).status_code == 404
        assert client.get(f"/uploads/{up}/comments/summary/", headers=h).status_code == 404
    assert client.post(f"/comments/{cm}/pin/", headers=ca["h"]("tb")).status_code == 404     # not their course
    assert client.post(f"/comments/{cm}/pin/", headers=ca["h"]("s1")).status_code == 403     # students never pin
    assert client.post(f"/comments/{cm}/pin/", headers=ca["h"]("ta")).status_code == 200
    # nobody can comment on a classmate's submission file
    assert client.get(f"/uploads/{ca['s3_file']}/comments/", headers=ca["h"]("s1")).status_code == 404
    assert client.post(f"/uploads/{ca['s1_file']}/comments/", headers=ca["h"]("s1"), json={"content": "mine"}).status_code == 200


# ── announcements, tutor, insights, search ────────────────────────────────────

def test_announcements_tutor_and_insights_are_course_scoped(ca):
    c1, client = ca["c1"], ca["client"]
    assert codes(ca, "get", f"/announcements/course/{c1}/", ["admin", "ta", "s1", "tb", "s2"]) == {
        "admin": 200, "ta": 200, "s1": 200, "tb": 403, "s2": 403}
    assert client.post(f"/announcements/course/{c1}/", headers=ca["h"]("tb"), json={"title": "x", "body": "y"}).status_code == 403
    assert client.post(f"/announcements/course/{c1}/", headers=ca["h"]("s1"), json={"title": "x", "body": "y"}).status_code == 403
    assert codes(ca, "get", f"/chat/sessions/{c1}/", ["ta", "s1", "tb", "s2"]) == {"ta": 200, "s1": 200, "tb": 403, "s2": 403}
    assert codes(ca, "get", f"/insights/course/{c1}", ["admin", "ta", "s1", "tb"]) == {"admin": 200, "ta": 200, "s1": 403, "tb": 403}
    assert codes(ca, "get", f"/courses/{c1}/analytics/", ["admin", "ta", "s1", "tb", "s2"]) == {
        "admin": 200, "ta": 200, "s1": 200, "tb": 403, "s2": 403}


def test_tutor_sessions_are_private_to_their_owner(ca):
    client = ca["client"]
    r = client.post(f"/chat/sessions/{ca['c1']}/", headers=ca["h"]("s1"))
    assert r.status_code == 200
    sid = r.json()["session_id"]
    assert client.get(f"/chat/sessions/{ca['c1']}/{sid}/messages/", headers=ca["h"]("s1")).status_code == 200
    for who in ("s3", "ta", "admin"):
        assert client.get(f"/chat/sessions/{ca['c1']}/{sid}/messages/", headers=ca["h"](who)).status_code == 404, who
        assert client.delete(f"/chat/sessions/{ca['c1']}/{sid}/", headers=ca["h"](who)).status_code == 404, who


def test_search_never_surfaces_other_courses_content(ca):
    def find(who, q, types):
        r = ca["client"].get("/search", params={"q": q, "types": types}, headers=ca["h"](who))
        assert r.status_code == 200, r.text
        return r.json()["results"]

    for q, types in (("photosynthesis", "materials"), ("photosynthesis", "announcements")):
        assert find("s1", q, types), (q, types)
        assert find("ta", q, types), (q, types)
        assert find("s2", q, types) == []
        assert find("tb", q, types) == []
    # students never find other students
    assert not [r for r in find("s1", "ca.test", "people")]
    assert not [r for r in find("s2", "s1", "people") if r["title"].startswith("s1")]


def test_catalogue_stays_visible_but_course_content_does_not_leak(ca):
    client = ca["client"]
    r = client.get(f"/courses/{ca['c1']}/", headers=ca["h"]("s2"))
    assert r.status_code == 200 and r.json()["name"] == "Biology" and r.json().get("meeting_url") in (None, "")
    assert client.get(f"/courses/user/{ca['s1_id']}/courses/", headers=ca["h"]("tb")).status_code == 403   # a teacher does not see a student's other courses
    assert client.get(f"/courses/user/{ca['s1_id']}/courses/", headers=ca["h"]("s1")).status_code == 200
    assert client.get(f"/courses/user/{ca['s1_id']}/courses/", headers=ca["h"]("admin")).status_code == 200


# ── handwriting verification (add-on on) ───────────────────────────────────────

def test_forensics_routes_are_limited_to_the_courses_teacher(ca):
    client = ca["client"]
    sub, a1, c1, s1 = ca["sub1"], ca["a1"], ca["c1"], ca["s1_id"]

    def detail(resp):
        try:
            return resp.json().get("detail")
        except Exception:
            return None

    # another teacher: submission / course / student ids look like they don't exist or are refused
    tb = ca["h"]("tb")
    assert client.get(f"/forensics/report/{sub}/", headers=tb).status_code == 404
    assert client.get(f"/forensics/comparison-data/{sub}/", headers=tb).status_code == 404
    assert detail(client.post(f"/forensics/analyze-submission/{sub}/", headers=tb)) == "Submission not found"
    assert client.post(f"/forensics/analyze-assignment/{a1}/", headers=tb).status_code == 404
    assert client.get(f"/forensics/statistics/course/{c1}/", headers=tb).status_code == 403
    assert client.get(f"/forensics/flagged-submissions/course/{c1}/", headers=tb).status_code == 403
    assert client.get(f"/forensics/enrollment-status/{s1}/", headers=tb).status_code == 404
    assert client.get(f"/forensics/baseline-sample/{ca['sample']}/image/", headers=tb).status_code == 404

    # the course's teacher and an admin are let in (the analysis itself may not exist yet)
    for who in ("ta", "admin"):
        h = ca["h"](who)
        assert detail(client.get(f"/forensics/report/{sub}/", headers=h)) != "Submission not found"
        assert client.get(f"/forensics/statistics/course/{c1}/", headers=h).status_code == 200
        assert client.get(f"/forensics/flagged-submissions/course/{c1}/", headers=h).status_code == 200
        assert client.get(f"/forensics/enrollment-status/{s1}/", headers=h).status_code == 200
        assert client.get(f"/forensics/baseline-sample/{ca['sample']}/image/", headers=h).status_code == 200
        assert client.post(f"/forensics/analyze-assignment/{a1}/", headers=h).status_code == 200
    # a student of another course can't see it, and students never read a classmate's report
    assert client.get(f"/forensics/report/{sub}/", headers=ca["h"]("s3")).status_code == 403
    assert client.get(f"/forensics/report/{sub}/", headers=ca["h"]("s2")).status_code == 403
    assert detail(client.get(f"/forensics/report/{sub}/", headers=ca["h"]("s1"))) != "You can only view your own submission reports"
    assert client.get(f"/forensics/enrollment-status/{s1}/", headers=ca["h"]("s3")).status_code == 403
    assert client.get(f"/forensics/baseline-sample/{ca['sample']}/image/", headers=ca["h"]("s3")).status_code == 403
    # a teacher with a student enrolled in BOTH teachers' courses may see that student
    db = ca["mt"].tenant_db(ca["inst"])
    from app.models.registered_course import RegisteredCourse

    db.add(RegisteredCourse(user_id=s1, course_id=ca["c2"]))
    db.commit()
    db.close()
    assert client.get(f"/forensics/enrollment-status/{s1}/", headers=tb).status_code == 200
