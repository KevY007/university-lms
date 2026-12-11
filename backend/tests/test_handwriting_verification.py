"""Handwriting verification: the per-institution add-on, the restored `/forensics` API and its isolation.

Real classical features run on synthetic handwriting (tests/handwriting_fixtures.py); only the
Gemini OCR call is stubbed. Every request gets its own fail-closed tenant session (``mt`` fixture).
"""
import asyncio
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from types import SimpleNamespace

import pytest

from app.core import addons as addons_module
from app.core.addons import HANDWRITING_VERIFICATION
from app.core.storage import LocalStorageProvider
from handwriting_fixtures import page_bytes

OFF_MESSAGE = "Handwriting verification isn't enabled for your institution. Ask the platform administrator."


@lru_cache(maxsize=None)
def _page(writer: str, seed: int) -> bytes:
    return page_bytes(writer, seed)


# ── environment ───────────────────────────────────────────────────────────────

@pytest.fixture
def hw(mt, tmp_path, monkeypatch):
    """Factory for institutions (with or without the add-on) that have a teacher, a student and a course."""
    import app.core.storage as storage_module

    store = LocalStorageProvider(tmp_path / "store")
    monkeypatch.setattr(storage_module, "_provider", store)

    ocr_calls = []

    async def fake_ocr(path):
        ocr_calls.append(str(path))
        return "Photosynthesis converts light energy into chemical energy stored in glucose.", 0.9

    monkeypatch.setattr("app.api.functions.forensic_orchestrator.extract_text_with_fallback", fake_ocr)
    monkeypatch.setattr("app.utils.gemini_ocr.extract_text_with_fallback", fake_ocr)

    def make(label, addons=None, **inst_kw):
        inst = mt.new_institution(f"HW {label}", f"hw-{label}", addons=list(addons or []), **inst_kw)
        w = mt.world(inst, label)
        env = SimpleNamespace(
            inst=inst, w=w, store=store,
            admin=mt.login(w["admin_email"]), teacher=mt.login(w["teacher_email"]), student=mt.login(w["student_email"]),
        )
        return env

    env = SimpleNamespace(mt=mt, make=make, store=store, ocr_calls=ocr_calls, client=mt.client)
    return env


def _enrol(hw, inst, n=3, writer="ada", seeds=(1, 2, 3, 4, 5)):
    for i in range(1, n + 1):
        r = hw.client.post(
            "/forensics/enroll/baseline-sample/", headers=inst.student, data={"sample_number": i},
            files={"file": (f"s{i}.jpg", _page(writer, seeds[i - 1]), "image/jpeg")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "accepted", r.json()


def _new_assignment(hw, inst, handwriting=True, expect=200):
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    r = hw.client.post(
        "/assignments/", headers=inst.teacher,
        data={"course_id": inst.w["course_id"], "title": f"hw-{inst.w['label']}", "deadline": deadline, "total_marks": "10",
              "requires_handwriting": "true" if handwriting else "false"},
    )
    assert r.status_code == expect, r.text
    return r.json() if expect == 200 else r


def _submit(hw, inst, assignment_id, writer, seed, student=None, student_id=None, course_id=None):
    """Store a handwritten image as the student's upload and submit it."""
    from app.models.course_upload import CourseUpload

    key = f"i{inst.inst}/course_uploads/{inst.w['course_id']}/sub-{writer}-{seed}.jpg"
    local = hw.store._safe(key)
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(_page(writer, seed))
    db = hw.mt.tenant_db(inst.inst)
    up = CourseUpload(course_id=inst.w["course_id"], uploader_id=student_id or inst.w["student_id"], name=f"{writer}-{seed}.jpg", location=key)
    db.add(up)
    db.commit()
    upload_id = up.id
    db.close()
    r = hw.client.post("/assignments/submissions/", headers=student or inst.student,
                       json={"assignment_id": assignment_id, "upload_id": upload_id})
    assert r.status_code == 200, r.text
    return r.json()


def _detail(hw, inst, submission_id, headers=None):
    r = hw.client.get(f"/assignments/submissions/{submission_id}/", headers=headers or inst.teacher)
    assert r.status_code == 200, r.text
    return r.json()


# ── add-on registry ───────────────────────────────────────────────────────────

def test_registry_validates_and_normalizes():
    assert addons_module.known_keys() == [HANDWRITING_VERIFICATION]
    assert addons_module.normalize_addons(None) == []
    assert addons_module.normalize_addons([HANDWRITING_VERIFICATION, HANDWRITING_VERIFICATION]) == [HANDWRITING_VERIFICATION]
    with pytest.raises(ValueError, match="Unknown add-on 'telepathy'"):
        addons_module.normalize_addons(["telepathy"])
    inst = SimpleNamespace(addons=[HANDWRITING_VERIFICATION])
    assert addons_module.institution_has_addon(inst, HANDWRITING_VERIFICATION)
    assert not addons_module.institution_has_addon(SimpleNamespace(addons=[]), HANDWRITING_VERIFICATION)
    assert not addons_module.institution_has_addon(None, HANDWRITING_VERIFICATION)
    assert addons_module.disabled_message(HANDWRITING_VERIFICATION) == OFF_MESSAGE


def test_new_institutions_have_no_addons(mt):
    from app.models.institution import Institution

    inst = mt.new_institution("Plain", "plain")
    db = mt.Session()
    assert db.query(Institution).filter(Institution.id == inst).one().addons == []
    db.close()


# ── platform administrator controls the add-on ────────────────────────────────

@pytest.fixture
def platform(mt):
    mt.add_user(None, "root@mt.test", "ADMIN", is_platform_admin=True)
    return mt.login("root@mt.test")


def _audit_rows(mt, action="UPDATE"):
    from app.models.audit_log import AuditLog

    db = mt.Session()
    rows = db.query(AuditLog).filter(AuditLog.institution_id.is_(None), AuditLog.action == action).order_by(AuditLog.id).all()
    out = [r.details for r in rows]
    db.close()
    return out


def test_platform_admin_toggles_addon_with_audit_trail(mt, platform):
    out = mt.client.post("/platform/institutions", headers=platform, json={"name": "Addon School", "admin": {"email": "o@addon.test"}})
    assert out.status_code == 201 and out.json()["institution"]["addons"] == []
    iid = out.json()["institution"]["id"]

    on = mt.client.patch(f"/platform/institutions/{iid}", headers=platform, json={"addons": [HANDWRITING_VERIFICATION]})
    assert on.status_code == 200 and on.json()["addons"] == [HANDWRITING_VERIFICATION]
    assert mt.client.get(f"/platform/institutions/{iid}", headers=platform).json()["addons"] == [HANDWRITING_VERIFICATION]
    listed = mt.client.get("/platform/institutions", headers=platform).json()["items"]
    assert next(i for i in listed if i["id"] == iid)["addons"] == [HANDWRITING_VERIFICATION]

    off = mt.client.patch(f"/platform/institutions/{iid}", headers=platform, json={"addons": []})
    assert off.status_code == 200 and off.json()["addons"] == []

    changes = [d["addons"] for d in _audit_rows(mt) if d and "addons" in d]
    assert changes == [
        {"before": [], "after": [HANDWRITING_VERIFICATION]},
        {"before": [HANDWRITING_VERIFICATION], "after": []},
    ]
    # an unchanged list isn't logged again
    mt.client.patch(f"/platform/institutions/{iid}", headers=platform, json={"addons": []})
    assert len([d for d in _audit_rows(mt) if d and "addons" in d]) == 2


def test_platform_validates_addon_keys_and_accepts_them_on_create(mt, platform):
    created = mt.client.post("/platform/institutions", headers=platform, json={
        "name": "Born Enabled", "addons": [HANDWRITING_VERIFICATION], "admin": {"email": "o@born.test"}})
    assert created.status_code == 201 and created.json()["institution"]["addons"] == [HANDWRITING_VERIFICATION]
    bad = mt.client.post("/platform/institutions", headers=platform, json={"name": "Nope", "addons": ["telepathy"], "admin": {"email": "o@nope.test"}})
    assert bad.status_code == 422 and "Unknown add-on" in bad.text
    iid = created.json()["institution"]["id"]
    bad_patch = mt.client.patch(f"/platform/institutions/{iid}", headers=platform, json={"addons": ["telepathy"]})
    assert bad_patch.status_code == 422
    still = mt.client.get(f"/platform/institutions/{iid}", headers=platform).json()["addons"]
    assert still == [HANDWRITING_VERIFICATION]          # a rejected request changes nothing


def test_institution_members_can_read_but_not_change_addons(hw):
    inst = hw.make("read", addons=[HANDWRITING_VERIFICATION])
    for who in (inst.admin, inst.teacher, inst.student):
        me = hw.client.get("/users/me/", headers=who).json()
        assert me["institution"]["addons"] == [HANDWRITING_VERIFICATION]
    assert hw.client.get("/institution", headers=inst.admin).json()["addons"] == [HANDWRITING_VERIFICATION]
    settings = hw.client.get("/institution/settings", headers=inst.admin).json()
    assert settings["profile"]["addons"] == [HANDWRITING_VERIFICATION]

    other = hw.make("self", addons=[])
    for path, body in (("/institution", {"addons": [HANDWRITING_VERIFICATION]}),
                       ("/institution/settings", {"addons": [HANDWRITING_VERIFICATION]})):
        r = hw.client.patch(path, headers=other.admin, json=body)
        assert r.status_code == 403 and "platform administrator" in r.json()["detail"]
    assert hw.client.get("/institution", headers=other.admin).json()["addons"] == []
    # ordinary profile edits still work
    ok = hw.client.patch("/institution", headers=other.admin, json={"name": "Renamed HW School"})
    assert ok.status_code == 200 and ok.json()["addons"] == []


def test_public_branding_never_exposes_addons(hw):
    hw.make("pub", addons=[HANDWRITING_VERIFICATION])
    body = hw.client.get("/public/institutions/hw-pub").json()
    assert set(body) == {"name", "slug", "logo_url"}


# ── enforcement when the add-on is off ────────────────────────────────────────

def _forensics_calls(inst, sample_id):
    """Every restored route, with ids that exist in this institution."""
    w = inst.w
    return [
        ("POST", "/forensics/enroll/baseline-sample/", {"data": {"sample_number": 1}, "files": {"file": ("a.jpg", b"x", "image/jpeg")}}, "student"),
        ("GET", "/forensics/enrollment-status/", {}, "student"),
        ("GET", f"/forensics/enrollment-status/{w['student_id']}/", {}, "teacher"),
        ("POST", f"/forensics/baseline-sample/{sample_id}/approve/", {}, "admin"),
        ("POST", f"/forensics/baseline-sample/{sample_id}/disapprove/", {"data": {"rejection_reason": "x"}}, "admin"),
        ("DELETE", f"/forensics/baseline-sample/{sample_id}/", {}, "admin"),
        ("GET", f"/forensics/baseline-sample/{sample_id}/image/", {}, "teacher"),
        ("POST", f"/forensics/analyze-submission/{w['submission_id']}/", {}, "teacher"),
        ("GET", f"/forensics/report/{w['submission_id']}/", {}, "teacher"),
        ("GET", f"/forensics/comparison-data/{w['submission_id']}/", {}, "teacher"),
        ("POST", f"/forensics/analyze-assignment/{w['assignment_id']}/", {}, "teacher"),
        ("GET", f"/forensics/statistics/course/{w['course_id']}/", {}, "teacher"),
        ("GET", f"/forensics/flagged-submissions/course/{w['course_id']}/", {}, "teacher"),
        ("GET", "/forensics-settings/", {}, "teacher"),
        ("PUT", "/forensics-settings/", {"json": {"min_baseline_samples": 4}}, "admin"),
        ("POST", "/forensics-settings/reset/", {}, "admin"),
    ]


def test_every_forensics_route_is_refused_without_the_addon(hw):
    inst = hw.make("off", addons=[])
    # a sample that exists (e.g. enrolled before the add-on was switched off): the add-on gate answers 403
    from app.models.handwriting_forensics import HandwritingBaselineSample

    db = hw.mt.tenant_db(inst.inst)
    sample = HandwritingBaselineSample(student_id=inst.w["student_id"], sample_number=1, is_approved=True)
    db.add(sample)
    db.commit()
    sample_id = sample.id
    db.close()
    for method, path, kw, who in _forensics_calls(inst, sample_id):
        r = hw.client.request(method, path, headers=getattr(inst, who), **kw)
        assert r.status_code == 403, f"{method} {path} -> {r.status_code} {r.text}"
        assert r.json()["detail"] == OFF_MESSAGE, f"{method} {path}"


def test_requires_handwriting_cannot_be_enabled_without_the_addon(hw):
    inst = hw.make("gate", addons=[])
    r = _new_assignment(hw, inst, handwriting=True, expect=403)
    assert r.json()["detail"] == OFF_MESSAGE
    plain = _new_assignment(hw, inst, handwriting=False)            # switching it off is always allowed
    assert plain["requires_handwriting"] is False
    upd = hw.client.patch(f"/assignments/{plain['id']}/", headers=inst.teacher, data={"requires_handwriting": "true"})
    assert upd.status_code == 403 and upd.json()["detail"] == OFF_MESSAGE
    off = hw.client.patch(f"/assignments/{plain['id']}/", headers=inst.teacher, data={"requires_handwriting": "false"})
    assert off.status_code == 200
    gen = hw.client.post("/ai-assistant/generate-assignment/", headers=inst.teacher, json={
        "course_id": inst.w["course_id"], "course_upload_id": inst.w["upload_id"], "num_questions": 2, "max_marks": 10,
        "deadline": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), "requires_handwriting": True})
    assert gen.status_code == 403 and gen.json()["detail"] == OFF_MESSAGE
    # with the add-on it may be set on a direct create
    on = hw.make("gate-on", addons=[HANDWRITING_VERIFICATION])
    assert _new_assignment(hw, on, handwriting=True)["requires_handwriting"] is True


def test_typed_plagiarism_does_not_need_the_addon(hw):
    inst = hw.make("typed", addons=[])
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    r = hw.client.post("/assignments/", headers=inst.teacher, data={
        "course_id": inst.w["course_id"], "title": "essay", "deadline": deadline, "total_marks": "10", "requires_typed_plagiarism": "true"})
    assert r.status_code == 200 and r.json()["requires_typed_plagiarism"] is True


# ── baseline enrolment (add-on on) ────────────────────────────────────────────

def test_baseline_enrolment_quality_gate_status_and_rules(hw):
    from PIL import Image
    import io

    inst = hw.make("enrol", addons=[HANDWRITING_VERIFICATION])
    # a tiny blank image is rejected by the quality gate and nothing is stored
    blank = io.BytesIO()
    Image.new("RGB", (300, 300), (250, 250, 250)).save(blank, "JPEG")
    rej = hw.client.post("/forensics/enroll/baseline-sample/", headers=inst.student, data={"sample_number": 1},
                         files={"file": ("blank.jpg", blank.getvalue(), "image/jpeg")})
    assert rej.status_code == 200 and rej.json()["status"] == "rejected" and rej.json()["rejection_reasons"]
    assert hw.client.get("/forensics/enrollment-status/", headers=inst.student).json()["total_samples"] == 0

    # non-images and non-students are refused
    assert hw.client.post("/forensics/enroll/baseline-sample/", headers=inst.student, data={"sample_number": 1},
                          files={"file": ("a.txt", b"hello", "text/plain")}).status_code == 400
    assert hw.client.post("/forensics/enroll/baseline-sample/", headers=inst.teacher, data={"sample_number": 1},
                          files={"file": ("a.jpg", _page("ada", 1), "image/jpeg")}).status_code == 403
    # sample number is validated
    assert hw.client.post("/forensics/enroll/baseline-sample/", headers=inst.student, data={"sample_number": 9},
                          files={"file": ("a.jpg", _page("ada", 1), "image/jpeg")}).status_code == 422

    _enrol(hw, inst, n=3)
    status = hw.client.get("/forensics/enrollment-status/", headers=inst.student).json()
    assert status["total_samples"] == 3 and status["approved_samples"] == 3 and status["is_enrollment_complete"] is True
    # teachers see a student's enrolment; students can't look up others
    seen = hw.client.get(f"/forensics/enrollment-status/{inst.w['student_id']}/", headers=inst.teacher)
    assert seen.status_code == 200 and seen.json()["approved_samples"] == 3
    assert hw.client.get(f"/forensics/enrollment-status/{inst.w['student_id']}/", headers=inst.student).status_code == 403

    # baseline images are stored under the institution's prefix
    samples = status["samples"]
    assert len(samples) == 3
    from app.models.handwriting_forensics import HandwritingBaselineSample
    import json

    db = hw.mt.tenant_db(inst.inst)
    rows = db.query(HandwritingBaselineSample).all()
    assert len(rows) == 3 and all(r.institution_id == inst.inst for r in rows)
    meta = json.loads(rows[0].embedding_vector_json)
    assert meta["original_path"].startswith(f"i{inst.inst}/handwriting_baselines/")
    assert meta["processed_path"].startswith(f"i{inst.inst}/preprocessed_baselines/")
    sample_id = rows[0].id
    db.close()

    # admin can disapprove then approve; a student can't delete an approved sample, an admin can
    dis = hw.client.post(f"/forensics/baseline-sample/{sample_id}/disapprove/", headers=inst.admin, data={"rejection_reason": "blurry"})
    assert dis.status_code == 200
    assert hw.client.get("/forensics/enrollment-status/", headers=inst.student).json()["approved_samples"] == 2
    assert hw.client.post(f"/forensics/baseline-sample/{sample_id}/approve/", headers=inst.teacher).status_code == 403
    assert hw.client.post(f"/forensics/baseline-sample/{sample_id}/approve/", headers=inst.admin).status_code == 200
    assert hw.client.delete(f"/forensics/baseline-sample/{sample_id}/", headers=inst.student).status_code == 403
    img = hw.client.get(f"/forensics/baseline-sample/{sample_id}/image/", headers=inst.teacher)
    assert img.status_code == 200
    assert hw.client.delete(f"/forensics/baseline-sample/{sample_id}/", headers=inst.admin).status_code == 200
    assert hw.client.get("/forensics/enrollment-status/", headers=inst.student).json()["total_samples"] == 2
    audited = hw.mt.Session()
    from app.models.audit_log import AuditLog

    actions = {(a.action, a.resource_type) for a in audited.query(AuditLog).filter(AuditLog.institution_id == inst.inst)}
    audited.close()
    assert {("UPLOAD", "BASELINE_SAMPLE"), ("UPDATE", "BASELINE_SAMPLE"), ("DELETE", "BASELINE_SAMPLE")} <= actions


def test_forensics_settings_are_per_institution_and_lazily_created(hw):
    a = hw.make("set-a", addons=[HANDWRITING_VERIFICATION])
    b = hw.make("set-b", addons=[HANDWRITING_VERIFICATION])
    first = hw.client.get("/forensics-settings/", headers=a.teacher).json()
    assert first["min_baseline_samples"] == 3 and float(first["writer_verification_threshold"]) == 0.60
    upd = hw.client.put("/forensics-settings/", headers=a.admin, json={"min_baseline_samples": 5, "writer_flag_threshold": 0.4})
    assert upd.status_code == 200 and upd.json()["min_baseline_samples"] == 5
    assert hw.client.put("/forensics-settings/", headers=a.teacher, json={"min_baseline_samples": 4}).status_code == 403
    # institution B is unaffected (its own row, still the defaults)
    assert hw.client.get("/forensics-settings/", headers=b.admin).json()["min_baseline_samples"] == 3
    reset = hw.client.post("/forensics-settings/reset/", headers=a.admin)
    assert reset.status_code == 200 and reset.json()["min_baseline_samples"] == 3
    from app.models.handwriting_forensics import ForensicsSettings

    db = hw.mt.Session()
    assert sorted(r.institution_id for r in db.query(ForensicsSettings).all()) == sorted([a.inst, b.inst])
    db.close()


# ── the full pipeline ─────────────────────────────────────────────────────────

def test_handwritten_submission_is_analysed_end_to_end(hw):
    inst = hw.make("flow", addons=[HANDWRITING_VERIFICATION])
    asg = _new_assignment(hw, inst)
    _enrol(hw, inst, n=3, writer="ada")

    genuine = _submit(hw, inst, asg["id"], "ada", 201)
    d = _detail(hw, inst, genuine["id"])
    assert d["forensic_analysis_completed"] is True and d["forensic_progress"] == 100
    assert d["ocr_status"] == "completed" and "Photosynthesis" in d["ocr_text"]
    assert hw.ocr_calls, "OCR should have been attempted for the handwritten submission"
    assert d["writer_verification_status"] in {"verified", "review_needed"}     # same writer: never flagged
    assert d["writer_similarity_score"] is not None and d["writer_similarity_score"] > 50

    # a different writer on a second student's account is flagged
    from app.models.user import User

    other_email = f"{inst.w['mark']}-student2@mt.test"
    other_id = hw.mt.add_user(inst.inst, other_email, "STUDENT")
    db = hw.mt.tenant_db(inst.inst)
    from app.models.registered_course import RegisteredCourse

    db.add(RegisteredCourse(user_id=other_id, course_id=inst.w["course_id"]))
    db.commit()
    db.close()
    other = hw.mt.login(other_email)
    for i in range(1, 4):
        r = hw.client.post("/forensics/enroll/baseline-sample/", headers=other, data={"sample_number": i},
                           files={"file": (f"o{i}.jpg", _page("ben", i), "image/jpeg")})
        assert r.json()["status"] == "accepted", r.json()
    impostor = _submit(hw, inst, asg["id"], "ada", 202, student=other, student_id=other_id)   # ada's hand under ben's name
    di = _detail(hw, inst, impostor["id"])
    assert di["writer_verification_status"] == "flagged", di
    assert di["writer_similarity_score"] < d["writer_similarity_score"]

    # the list endpoint carries the same quick-overview fields
    lst = hw.client.get(f"/assignments/submissions/assignment/{asg['id']}/", headers=inst.teacher).json()
    by_id = {s["id"]: s for s in lst}
    assert by_id[genuine["id"]]["writer_verification_status"] == d["writer_verification_status"]
    assert by_id[impostor["id"]]["writer_verification_status"] == "flagged"

    # report, comparison data, statistics and the flagged queue
    rep = hw.client.get(f"/forensics/report/{impostor['id']}/", headers=inst.teacher)
    assert rep.status_code == 200 and rep.json()["authenticity_analysis"]["flagged"] is True
    assert hw.client.get(f"/forensics/report/{genuine['id']}/", headers=inst.student).status_code == 200      # own report
    assert hw.client.get(f"/forensics/report/{impostor['id']}/", headers=inst.student).status_code == 403    # not theirs
    cmp_ = hw.client.get(f"/forensics/comparison-data/{impostor['id']}/", headers=inst.teacher)
    assert cmp_.status_code == 200
    stats = hw.client.get(f"/forensics/statistics/course/{inst.w['course_id']}/", headers=inst.teacher).json()
    assert stats["authenticity_flagged"] >= 1 and stats["total_submissions"] >= 2
    flagged = hw.client.get(f"/forensics/flagged-submissions/course/{inst.w['course_id']}/", headers=inst.teacher).json()
    assert any(s["submission_id"] == impostor["id"] and s["flagged_for"]["authenticity"] for s in flagged["submissions"])

    # manual re-run (teacher) + batch run answer without error
    again = hw.client.post(f"/forensics/analyze-submission/{impostor['id']}/", headers=inst.teacher, data={"run_ocr": "true"})
    assert again.status_code == 200 and again.json()["status"] == "completed", again.text
    batch = hw.client.post(f"/forensics/analyze-assignment/{asg['id']}/", headers=inst.teacher)
    assert batch.status_code == 200 and batch.json()["total_submissions"] >= 0

    # the submitted work and results are stamped with the institution
    from app.models.handwriting_forensics import WriterVerificationResult

    s = hw.mt.Session()
    assert {r.institution_id for r in s.query(WriterVerificationResult).all()} == {inst.inst}
    s.close()


def test_resubmission_is_analysed_again(hw):
    inst = hw.make("resub", addons=[HANDWRITING_VERIFICATION])
    asg = _new_assignment(hw, inst)
    _enrol(hw, inst, n=3, writer="cleo")
    first = _submit(hw, inst, asg["id"], "cleo", 301)
    assert _detail(hw, inst, first["id"])["forensic_analysis_completed"] is True
    again = _submit(hw, inst, asg["id"], "cleo", 302)
    assert again["id"] == first["id"]                                        # same submission row, new file
    d = _detail(hw, inst, first["id"])
    assert d["forensic_analysis_completed"] is True and d["forensic_progress"] == 100


# ── add-on switched off after data exists ─────────────────────────────────────

def test_switching_the_addon_off_hides_data_without_deleting_it(hw, platform):
    inst = hw.make("roundtrip", addons=[HANDWRITING_VERIFICATION])
    asg = _new_assignment(hw, inst)
    _enrol(hw, inst, n=3, writer="dev")
    sub = _submit(hw, inst, asg["id"], "dev", 401)
    on_detail = _detail(hw, inst, sub["id"])
    assert on_detail["writer_verification_status"] is not None

    def patch(addons):
        r = hw.client.patch(f"/platform/institutions/{inst.inst}", headers=platform, json={"addons": addons})
        assert r.status_code == 200, r.text

    patch([])
    # API closed, data kept, serialisation still works with null writer fields
    assert hw.client.get("/forensics/enrollment-status/", headers=inst.student).status_code == 403
    assert hw.client.get(f"/forensics/report/{sub['id']}/", headers=inst.teacher).status_code == 403
    off_detail = _detail(hw, inst, sub["id"])
    assert off_detail["writer_verification_status"] is None and off_detail["writer_similarity_score"] is None
    assert off_detail["forensic_analysis_completed"] is True
    lst = hw.client.get(f"/assignments/submissions/assignment/{asg['id']}/", headers=inst.teacher).json()
    assert lst[0]["writer_verification_status"] is None
    # a NEW handwritten-flagged submission is not analysed while the add-on is off, and isn't marked completed
    from app.models.assignment import AssignmentSubmission, Assignment

    db = hw.mt.tenant_db(inst.inst)
    other_asg = Assignment(course_id=inst.w["course_id"], created_by_id=inst.w["teacher_id"], title="legacy",
                           deadline=datetime.now(timezone.utc) + timedelta(days=3), requires_handwriting=True, status="published")
    db.add(other_asg)
    db.commit()
    other_id = other_asg.id
    db.close()
    skipped = _submit(hw, inst, other_id, "dev", 402)
    sd = _detail(hw, inst, skipped["id"])
    assert sd["forensic_analysis_completed"] is False and sd["ocr_status"] == "pending"

    patch([HANDWRITING_VERIFICATION])
    back = _detail(hw, inst, sub["id"])
    assert back["writer_verification_status"] == on_detail["writer_verification_status"]
    assert back["writer_similarity_score"] == on_detail["writer_similarity_score"]
    assert hw.client.get("/forensics/enrollment-status/", headers=inst.student).json()["total_samples"] == 3
    # …and the held-back submission can now be analysed
    redo = hw.client.post(f"/forensics/analyze-submission/{skipped['id']}/", headers=inst.teacher)
    assert redo.status_code == 200 and redo.json()["status"] == "completed"


# ── AI controls ───────────────────────────────────────────────────────────────

def test_ai_block_reason_matrix(mt):
    """Why OCR is (not) allowed: platform switch, institution admin switch, daily quota."""
    from app.core.ai_access import ai_block_reason
    from app.models.institution import AiUsage, Institution

    inst = mt.new_institution("AI matrix", "ai-matrix")
    db = mt.Session()
    assert ai_block_reason(db, inst) is None
    assert "inside an institution" in ai_block_reason(db, None)
    row = db.query(Institution).filter(Institution.id == inst).one()
    row.ai_admin_enabled = False
    db.commit()
    assert "turned off" in ai_block_reason(db, inst)
    row.ai_admin_enabled, row.ai_enabled = True, False
    db.commit()
    assert "not enabled" in ai_block_reason(db, inst)
    row.ai_enabled, row.ai_daily_quota = True, 1
    db.add(AiUsage(institution_id=inst, user_id=None, task="chat", model="x"))
    db.commit()
    assert "daily AI allowance" in ai_block_reason(db, inst)
    row.ai_daily_quota = 5
    db.commit()
    assert ai_block_reason(db, inst) is None
    db.close()


def test_ocr_is_skipped_when_ai_is_off_but_verification_still_runs(hw):
    inst = hw.make("ai-off", addons=[HANDWRITING_VERIFICATION])
    from app.models.institution import Institution

    s = hw.mt.Session()
    s.query(Institution).filter(Institution.id == inst.inst).one().ai_admin_enabled = False
    s.commit()
    s.close()

    asg = _new_assignment(hw, inst)
    _enrol(hw, inst, n=3, writer="ada")
    sub = _submit(hw, inst, asg["id"], "ada", 501)
    d = _detail(hw, inst, sub["id"])
    assert hw.ocr_calls == [], "no OCR call may be made while AI is off"
    assert not d["ocr_text"] and d["forensic_analysis_completed"] is True       # the pipeline still finishes
    rep = hw.client.get(f"/forensics/report/{sub['id']}/", headers=inst.teacher).json()
    assert rep["ocr_analysis"]["status"] == "failed" and rep["ocr_analysis"]["word_count"] == 0   # the OCR step is marked failed
    assert d["writer_verification_status"] in {"verified", "review_needed"} and d["writer_similarity_score"] > 0


def test_ocr_usage_is_attributed_to_the_institution(hw, monkeypatch):
    """complete_vision records one ai_usage row (task 'vision') for the institution in the usage context."""
    from app.core import llm
    from app.models.institution import AiUsage

    inst = hw.make("usage", addons=[HANDWRITING_VERIFICATION])
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    llm.reset_state()

    class FakeResp:
        status_code = 200
        headers = {}

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "hello world"}]}}]}

    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(url)
        return FakeResp()

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    llm.set_usage_context(inst.inst, inst.w["student_id"])
    try:
        res = llm.complete_vision("read this", b"\x89PNG-fake", "image/png")
    finally:
        llm.clear_usage_context()
    assert res.text == "hello world" and "gemini-3.5-flash-lite" in calls[0]
    s = hw.mt.Session()
    rows = s.query(AiUsage).filter(AiUsage.institution_id == inst.inst, AiUsage.task == "vision").all()
    s.close()
    assert len(rows) == 1 and rows[0].model.startswith("gemini:")


def test_vision_falls_back_to_the_next_model(monkeypatch):
    from app.core import llm

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("LLM_VISION_MODELS", "gemini:model-a,gemini:model-b")
    llm.reset_state()

    class Resp:
        def __init__(self, status, body=None):
            self.status_code, self._body, self.headers, self.text = status, body or {}, {}, "limit"

        def json(self):
            return self._body

    seen = []

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.append(url)
        if "model-a" in url:
            return Resp(429)
        return Resp(200, {"candidates": [{"content": {"parts": [{"text": "from b"}]}}]})

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    res = llm.complete_vision("p", b"img", "image/jpeg")
    assert res.text == "from b" and res.model == "model-b"
    assert any("model-a" in u for u in seen) and any("model-b" in u for u in seen)
    llm.reset_state()


def test_vision_without_a_key_is_a_clear_error(monkeypatch):
    from app.core import llm

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm.LLMNotConfigured):
        llm.complete_vision("p", b"img")


# ── isolation between institutions ────────────────────────────────────────────

def test_other_institutions_cannot_reach_forensic_data(hw, platform):
    a = hw.make("iso-a", addons=[HANDWRITING_VERIFICATION])
    b = hw.make("iso-b", addons=[HANDWRITING_VERIFICATION])      # has the add-on, so only isolation can refuse it
    asg = _new_assignment(hw, a)
    _enrol(hw, a, n=3, writer="ada")
    sub = _submit(hw, a, asg["id"], "ada", 601)

    from app.models.handwriting_forensics import HandwritingBaselineSample

    s = hw.mt.tenant_db(a.inst)
    sample_id = s.query(HandwritingBaselineSample).first().id
    s.close()

    # B's roles get 404 for every one of A's ids, on every restored route
    attacks = [
        ("GET", f"/forensics/enrollment-status/{a.w['student_id']}/", "teacher"),
        ("POST", f"/forensics/baseline-sample/{sample_id}/approve/", "admin"),
        ("POST", f"/forensics/baseline-sample/{sample_id}/disapprove/", "admin"),
        ("DELETE", f"/forensics/baseline-sample/{sample_id}/", "admin"),
        ("GET", f"/forensics/baseline-sample/{sample_id}/image/", "teacher"),
        ("POST", f"/forensics/analyze-submission/{sub['id']}/", "teacher"),
        ("GET", f"/forensics/report/{sub['id']}/", "teacher"),
        ("GET", f"/forensics/comparison-data/{sub['id']}/", "teacher"),
        ("POST", f"/forensics/analyze-assignment/{asg['id']}/", "teacher"),
        ("GET", f"/forensics/statistics/course/{a.w['course_id']}/", "teacher"),
        ("GET", f"/forensics/flagged-submissions/course/{a.w['course_id']}/", "teacher"),
    ]
    for method, path, who in attacks:
        kw = {"data": {"rejection_reason": "x"}} if path.endswith("/disapprove/") else {}
        r = hw.client.request(method, path, headers=getattr(b, who), **kw)
        assert r.status_code == 404, f"{method} {path} as B {who} -> {r.status_code} {r.text}"
    # A's data is untouched and B's own views are empty
    assert hw.client.get("/forensics/enrollment-status/", headers=a.student).json()["total_samples"] == 3
    assert hw.client.get("/forensics/enrollment-status/", headers=b.student).json()["total_samples"] == 0
    assert hw.client.get(f"/assignments/submissions/assignment/{asg['id']}/", headers=b.teacher).status_code == 404
    assert hw.client.get(f"/assignments/submissions/{sub['id']}/", headers=b.teacher).status_code == 404

    # enabling the add-on for one institution never enables it for another
    c = hw.make("iso-c", addons=[])
    assert hw.client.get("/forensics/enrollment-status/", headers=c.student).status_code == 403
    r = hw.client.patch(f"/platform/institutions/{c.inst}", headers=platform, json={"addons": [HANDWRITING_VERIFICATION]})
    assert r.status_code == 200
    assert hw.client.get("/forensics/enrollment-status/", headers=c.student).status_code == 200
    d = hw.make("iso-d", addons=[])
    assert hw.client.get("/forensics/enrollment-status/", headers=d.student).status_code == 403


def test_platform_admin_cannot_use_forensics_and_entered_tokens_follow_the_institution(hw, platform):
    on = hw.make("enter-on", addons=[HANDWRITING_VERIFICATION])
    off = hw.make("enter-off", addons=[])
    assert hw.client.get("/forensics/enrollment-status/", headers=platform).status_code in (401, 403)
    for inst, expect in ((on, 200), (off, 403)):
        entered = hw.client.post(f"/platform/institutions/{inst.inst}/enter", headers=platform)
        assert entered.status_code == 200, entered.text
        tok = {"Authorization": f"Bearer {entered.json()['access_token']}"}
        r = hw.client.get("/forensics-settings/", headers=tok)
        assert r.status_code == expect, r.text
        if expect == 403:
            assert r.json()["detail"] == OFF_MESSAGE


# ── model quick-look (kept as a regression guard) ─────────────────────────────

def test_verifier_separates_same_and_different_writers(tmp_path):
    """Four enrolment pages per writer, unseen query pages: same-writer scores must clearly beat
    different-writer scores and different writers must never be 'VERIFIED'."""
    from app.utils.ensemble_verifier import EnsembleWriterVerifier
    from app.utils.image_preprocessor import HandwritingPreprocessor
    from app.utils.writer_inputs import prepare_query_image
    from handwriting_fixtures import save_page

    pre = HandwritingPreprocessor()
    verifier = EnsembleWriterVerifier(use_mobilenet=False)
    writers = ["ada", "ben"]
    baselines = {}
    for w in writers:
        procs = []
        for n in (1, 2, 3):
            raw = tmp_path / f"{w}{n}.jpg"
            save_page(raw, w, n)
            enh = tmp_path / f"{w}{n}e.jpg"          # what enrolment stores as the sample's original
            pre.enhance_for_baseline_enrollment(raw, enh, target_dpi=300, aggressive_enhancement=True)
            procs.append(enh)
        baselines[w] = procs
    same, diff, diff_decisions = [], [], []
    for qw in writers:
        q = tmp_path / f"q-{qw}.jpg"
        save_page(q, qw, 901)
        query, _tmp = prepare_query_image(q, f"test-{qw}")       # the submission gets the same enhancement
        for bw in writers:
            r = verifier.verify(baseline_image_paths=baselines[bw], query_image_path=str(query))
            assert r["decision"] != "ERROR", r
            (same if qw == bw else diff).append(r["score"])
            if qw != bw:
                diff_decisions.append(r["decision"])
    assert min(same) > max(diff) + 5, (same, diff)
    assert min(same) > 85 and max(diff) < 85, (same, diff)
    assert "VERIFIED" not in diff_decisions


def test_skew_detection_ignores_slanted_handwriting_and_finds_real_rotation():
    import cv2
    import numpy as np
    from app.utils.image_preprocessor import HandwritingPreprocessor

    pre = HandwritingPreprocessor()
    # near-vertical strokes (slanted handwriting) must not read as page rotation
    slanted = np.full((800, 800), 220, np.uint8)
    for x in range(80, 720, 40):
        cv2.line(slanted, (x, 100), (x + 260, 700), 20, 4)             # ~23 degrees from vertical
    assert abs(pre._detect_skew(slanted)) < 1.0
    # a page whose ruled lines are rotated by 4 degrees reads as ~4 degrees
    ruled = np.full((800, 800), 220, np.uint8)
    for y in range(120, 700, 60):
        cv2.line(ruled, (40, y), (760, y), 30, 3)
    rot = cv2.warpAffine(ruled, cv2.getRotationMatrix2D((400, 400), 4, 1.0), (800, 800), borderValue=220)
    assert 2.5 < abs(pre._detect_skew(rot)) < 5.5
