"""Files, WebSockets, storage keys, AI gates/usage and bootstrap seeding under multi-institution rules."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from starlette.websockets import WebSocketDisconnect

from app.core import llm
from app.models.institution import AiUsage, Institution
from app.models.user import User


@pytest.fixture
def two_inst(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    return mt, a, b, wa, wb


# ── storage keys & file serving ───────────────────────────────────────────────

def test_tenant_key_helpers():
    from app.core.storage import key_institution, tenant_key

    assert tenant_key(7, "course_uploads/1/2.pdf") == "i7/course_uploads/1/2.pdf"
    assert tenant_key(7, "/i7/x.pdf") == "i7/x.pdf"            # idempotent
    assert tenant_key(None, "a/b") == "a/b"
    assert key_institution("i7/course_uploads/1.pdf") == 7
    assert key_institution("data/i12/branding/logo.png") == 12
    assert key_institution("course_uploads/1/2.pdf") is None    # legacy keys carry no owner
    assert key_institution("items/3.pdf") is None


def test_upload_is_stored_under_the_institution_prefix(two_inst, tmp_path, monkeypatch):
    from app.core import storage as storage_module

    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    mt, a, b, wa, wb = two_inst
    teacher = mt.login(wa["teacher_email"])
    r = mt.client.post(
        "/course-uploads/", headers=teacher,
        data={"course_id": wa["course_id"], "access_role": "Student", "is_course_material": "true"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 200, r.text
    loc = r.json()["location"]
    assert loc.startswith(f"data/i{a}/course_uploads/{wa['course_id']}/")
    assert (tmp_path / loc).read_bytes() == b"hello"
    # B's teacher cannot upload into A's course
    other = mt.login(wb["teacher_email"])
    denied = mt.client.post("/course-uploads/", headers=other, data={"course_id": wa["course_id"], "access_role": "Student"},
                            files={"file": ("x.txt", b"x", "text/plain")})
    assert denied.status_code == 404


def test_file_endpoint_requires_login_and_owning_institution(two_inst, tmp_path, monkeypatch):
    from app.api.routers import files as files_router
    from app.core import storage as storage_module

    mt, a, b, wa, wb = two_inst
    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    monkeypatch.setattr(files_router, "BASE_DATA_DIR", tmp_path / "data")
    (tmp_path / "data" / f"i{a}").mkdir(parents=True)
    (tmp_path / "data" / f"i{a}" / "secret.txt").write_text("alpha secret")
    (tmp_path / "data" / "legacy").mkdir(parents=True)
    (tmp_path / "data" / "legacy" / "old.txt").write_text("legacy alpha file")
    db = mt.tenant_db(a)
    from app.models.course_upload import CourseUpload
    db.add(CourseUpload(course_id=wa["course_id"], uploader_id=wa["teacher_id"], name="old.txt", location="legacy/old.txt"))
    # the secret file is course material of A's course (an unrecorded key is admin-only, see test_course_access)
    db.add(CourseUpload(course_id=wa["course_id"], uploader_id=wa["teacher_id"], name="secret.txt", location=f"data/i{a}/secret.txt", is_course_material=True))
    db.commit()
    db.close()

    path = f"/api/files/i{a}/secret.txt"
    assert mt.client.get(path).status_code == 401                                   # anonymous
    alpha = mt.login(wa["student_email"])
    bravo = mt.login(wb["student_email"])
    ok = mt.client.get(path, headers=alpha)
    assert ok.status_code == 200 and ok.text == "alpha secret"
    token = alpha["Authorization"].split(" ", 1)[1]
    assert mt.client.get(path, params={"token": token}).status_code == 200            # <img src> style
    assert mt.client.get(path, headers=bravo).status_code == 404                      # other institution
    assert mt.client.get("/api/files/legacy/old.txt", headers=alpha).status_code == 200   # legacy key owned via upload row
    assert mt.client.get("/api/files/legacy/old.txt", headers=bravo).status_code == 404
    assert mt.client.get("/api/files/../../etc/passwd", headers=alpha).status_code in (404, 403)


def test_file_endpoint_serves_keys_stored_at_the_storage_root(two_inst, tmp_path, monkeypatch):
    """Keys written with save_path() (e.g. handwriting baselines) live at the storage root, not under data/."""
    from app.core import storage as storage_module

    mt, a, b, wa, wb = two_inst
    provider = storage_module.LocalStorageProvider(tmp_path)
    monkeypatch.setattr(storage_module, "_provider", provider)
    src = tmp_path / "src.png"
    src.write_bytes(b"\x89PNG baseline")
    key = f"i{a}/handwriting_baselines/{wa['student_id']}/sample_1.png"
    provider.save_path(src, key)
    assert (tmp_path / key).exists() and not (tmp_path / "data" / key).exists()

    alpha = mt.login(wa["student_email"])           # the student the baseline belongs to
    bravo = mt.login(wb["student_email"])
    ok = mt.client.get(f"/api/files/{key}", headers=alpha)
    assert ok.status_code == 200 and ok.content == b"\x89PNG baseline"
    assert mt.client.get(f"/api/files/{key}", headers=bravo).status_code == 404       # other institution
    assert mt.client.get(f"/api/files/{key}").status_code == 401                      # anonymous


def test_local_storage_refuses_path_traversal(tmp_path):
    from app.core.storage import LocalStorageProvider

    storage = LocalStorageProvider(tmp_path / "root")
    (tmp_path / "root").mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("x")
    with pytest.raises(ValueError):
        storage.save_path(outside, "../escaped.txt")
    assert storage.resolve("../outside.txt") is None
    storage.delete_prefix("../")           # must not wipe the parent directory
    storage.delete_prefix("")
    assert outside.exists()


# ── chatroom WebSocket ───────────────────────────────────────────────────────

def test_websocket_is_scoped_to_the_callers_institution(two_inst):
    mt, a, b, wa, wb = two_inst
    admin_a = mt.login(wa["admin_email"])["Authorization"].split(" ", 1)[1]
    student_a = mt.login(wa["student_email"])["Authorization"].split(" ", 1)[1]
    teacher_b = mt.login(wb["teacher_email"])["Authorization"].split(" ", 1)[1]

    with mt.client.websocket_connect(f"/chatroom/{wa['course_id']}/ws?token={student_a}") as ws:
        first = json.loads(ws.receive_text())
        assert first["type"] == "room_info"

    # an admin (or teacher) of ANOTHER institution cannot join by guessing the course id
    for token in (admin_a, student_a):
        with pytest.raises(WebSocketDisconnect):
            with mt.client.websocket_connect(f"/chatroom/{wb['course_id']}/ws?token={token}") as ws:
                ws.receive_text()
    with pytest.raises(WebSocketDisconnect):
        with mt.client.websocket_connect(f"/chatroom/{wa['course_id']}/ws?token={teacher_b}") as ws:
            ws.receive_text()
    with pytest.raises(WebSocketDisconnect):
        with mt.client.websocket_connect(f"/chatroom/{wa['course_id']}/ws?token=garbage") as ws:
            ws.receive_text()


def test_suspended_institution_websocket_is_refused(two_inst):
    mt, a, b, wa, wb = two_inst
    token = mt.login(wa["student_email"])["Authorization"].split(" ", 1)[1]
    db = mt.Session()
    db.query(Institution).filter(Institution.id == a).update({"is_active": False})
    db.commit()
    db.close()
    with pytest.raises(WebSocketDisconnect):
        with mt.client.websocket_connect(f"/chatroom/{wa['course_id']}/ws?token={token}") as ws:
            ws.receive_text()


# ── AI gates and usage ───────────────────────────────────────────────────────

def _fake_groq(monkeypatch, text="ok"):
    class Resp:
        status_code = 200
        headers = {}
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: Resp())


def test_llm_calls_are_recorded_against_the_institution(two_inst, monkeypatch):
    mt, a, b, wa, wb = two_inst
    _fake_groq(monkeypatch)
    llm.set_usage_context(a, wa["teacher_id"])
    try:
        llm.complete("fast", [{"role": "user", "content": "hi"}], models=["groq:openai/gpt-oss-20b"])
    finally:
        llm.clear_usage_context()
    llm.complete("fast", [{"role": "user", "content": "no context"}], models=["groq:openai/gpt-oss-20b"])  # not recorded
    db = mt.Session()
    rows = db.query(AiUsage).all()
    db.close()
    assert len(rows) == 1 and rows[0].institution_id == a and rows[0].user_id == wa["teacher_id"]
    assert rows[0].task == "fast" and rows[0].model == "groq:openai/gpt-oss-20b"


def _chat_url(w):
    return f"/chat/sessions/{w['course_id']}/{w['chat_session_id']}/messages/"


def test_ai_disabled_by_platform_or_admin_blocks_ai_endpoints(two_inst, monkeypatch):
    mt, a, b, wa, wb = two_inst
    _fake_groq(monkeypatch)
    student = mt.login(wa["student_email"])
    # student owns the world's chat session
    def set_flags(**flags):
        db = mt.Session()
        db.query(Institution).filter(Institution.id == a).update(flags)
        db.commit()
        db.close()

    set_flags(ai_enabled=False)
    r = mt.client.post(_chat_url(wa), json={"content": "hi"}, headers=student)
    assert r.status_code == 403 and "not enabled for this institution" in r.json()["detail"]
    set_flags(ai_enabled=True, ai_admin_enabled=False)
    r = mt.client.post(_chat_url(wa), json={"content": "hi"}, headers=student)
    assert r.status_code == 403 and "turned off for your institution" in r.json()["detail"]
    pq = mt.client.post("/ai-assistant/practice-quiz/", json={"course_id": wa["course_id"], "num_questions": 2}, headers=student)
    assert pq.status_code == 403
    # B was never affected
    assert mt.login(wb["student_email"])


def test_daily_quota_blocks_then_resets_with_a_new_day(two_inst, monkeypatch):
    mt, a, b, wa, wb = two_inst
    student = mt.login(wa["student_email"])
    db = mt.Session()
    db.query(Institution).filter(Institution.id == a).update({"ai_daily_quota": 2})
    now = datetime.now(timezone.utc)
    db.add_all([AiUsage(institution_id=a, user_id=wa["teacher_id"], task="chat", created_at=now) for _ in range(2)])
    db.commit()
    db.close()
    r = mt.client.post(_chat_url(wa), json={"content": "hi"}, headers=student)
    assert r.status_code == 429 and "daily AI allowance (2" in r.json()["detail"] and "Retry-After" in r.headers

    # usage from yesterday does not count; and B's usage never counts against A
    db = mt.Session()
    db.query(AiUsage).delete()
    db.add_all([AiUsage(institution_id=a, task="chat", created_at=now - timedelta(days=1)) for _ in range(5)])
    db.add_all([AiUsage(institution_id=b, task="chat", created_at=now) for _ in range(5)])
    db.commit()
    db.close()
    _fake_groq(monkeypatch, "answer")
    assert mt.client.post(_chat_url(wa), json={"content": "hi"}, headers=student).status_code != 429


# ── bootstrap / seeding ───────────────────────────────────────────────────────

def test_seeder_creates_dev_accounts_idempotently(mt, monkeypatch):
    from app.seeders.admin_seeder import AdminSeeder

    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("PLATFORM_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("PLATFORM_ADMIN_PASSWORD", raising=False)
    for _ in range(2):
        db = mt.Session()
        AdminSeeder.seed(db)
        db.close()
    db = mt.Session()
    users = {u.email: u for u in db.query(User).all()}
    db.close()
    assert set(users) == {"platform@unilms.local", "admin@admin.com"}
    assert users["platform@unilms.local"].is_platform_admin and users["platform@unilms.local"].institution_id is None
    assert users["admin@admin.com"].institution_id is not None and not users["admin@admin.com"].is_platform_admin
    assert mt.login("platform@unilms.local", "platform")


def test_seeder_in_production_has_no_default_accounts(mt, monkeypatch):
    from app.seeders.admin_seeder import AdminSeeder

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("PLATFORM_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("PLATFORM_ADMIN_PASSWORD", raising=False)
    db = mt.Session()
    AdminSeeder.seed(db)
    assert db.query(User).count() == 0 and db.query(Institution).count() == 0
    monkeypatch.setenv("PLATFORM_ADMIN_EMAIL", "Owner@Example.test")
    monkeypatch.setenv("PLATFORM_ADMIN_PASSWORD", "Production-pass-1")
    AdminSeeder.seed(db)
    AdminSeeder.seed(db)
    owners = db.query(User).all()
    db.close()
    assert [(u.email, u.is_platform_admin) for u in owners] == [("owner@example.test", True)]
    assert mt.login("owner@example.test", "Production-pass-1")


def test_seeder_will_not_promote_an_existing_regular_account(mt, monkeypatch):
    from app.seeders.admin_seeder import AdminSeeder

    a = mt.new_institution()
    mt.add_user(a, "someone@mt.test", "STUDENT")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("PLATFORM_ADMIN_EMAIL", "someone@mt.test")
    monkeypatch.setenv("PLATFORM_ADMIN_PASSWORD", "Production-pass-1")
    db = mt.Session()
    AdminSeeder.seed(db)
    user = db.query(User).filter(User.email == "someone@mt.test").one()
    db.close()
    assert user.is_platform_admin is False


def test_sqladmin_is_not_mounted_outside_development():
    from app.core.settings import config

    paths = {getattr(r, "path", "") for r in __import__("app.main", fromlist=["app"]).app.routes}
    assert ("/admin" in paths or any(p.startswith("/admin") for p in paths)) == (config.ENVIRONMENT == "development")
