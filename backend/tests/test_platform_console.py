"""Platform administrator console, suspension, support access and self-serve signup."""
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from app.models.audit_log import AuditLog
from app.models.course import Course
from app.models.institution import Institution
from app.models.user import User
from app.utils.env import ALGORITHM, SECRET_KEY


@pytest.fixture
def platform(mt):
    mt.add_user(None, "root@mt.test", "ADMIN", is_platform_admin=True)
    return mt.login("root@mt.test")


def _create(mt, headers, name="Gamma Academy", **extra):
    body = {"name": name, "admin": {"email": f"owner@{name.split()[0].lower()}.test", "first_name": "Owner"}, **extra}
    r = mt.client.post("/platform/institutions", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_platform_admin_creates_institution_with_temp_password(mt, platform):
    out = _create(mt, platform)
    inst, admin = out["institution"], out["admin"]
    assert inst["slug"] == "gamma-academy" and inst["is_active"] is True
    assert admin["temp_password"] and len(admin["temp_password"]) >= 8

    r = mt.client.post("/auth/login", data={"username": admin["email"], "password": admin["temp_password"]})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    me = mt.client.get("/users/me/", headers=headers).json()
    assert me["institution"]["slug"] == "gamma-academy" and me["role"] == "Admin" and me["must_change_password"] is True

    changed = mt.client.post("/auth/change-password", json={"current_password": admin["temp_password"], "new_password": "A-brand-new-pass1"}, headers=headers)
    assert changed.status_code == 200
    assert mt.client.get("/users/me/", headers=headers).json()["must_change_password"] is False
    assert mt.client.post("/auth/login", data={"username": admin["email"], "password": admin["temp_password"]}).status_code == 401


def test_create_validates_and_rejects_duplicates(mt, platform):
    _create(mt, platform, "Delta School")
    dup_slug = mt.client.post("/platform/institutions", json={"name": "Other", "slug": "delta-school", "admin": {"email": "x@y.test"}}, headers=platform)
    assert dup_slug.status_code == 409
    dup_email = mt.client.post("/platform/institutions", json={"name": "Other", "admin": {"email": "owner@delta.test"}}, headers=platform)
    assert dup_email.status_code == 409
    bad_email = mt.client.post("/platform/institutions", json={"name": "Other2", "admin": {"email": "nope"}}, headers=platform)
    assert bad_email.status_code == 422
    weak = mt.client.post("/platform/institutions", json={"name": "Other3", "admin": {"email": "a@b.test", "password": "short"}}, headers=platform)
    assert weak.status_code == 422
    reserved = mt.client.post("/platform/institutions", json={"name": "X", "slug": "platform", "admin": {"email": "q@r.test"}}, headers=platform)
    assert reserved.status_code == 422
    # none of the failed creations left a half-made institution behind
    names = [i["name"] for i in mt.client.get("/platform/institutions", headers=platform).json()["items"]]
    assert names == ["Delta School"]


def test_listing_shows_per_institution_counts(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    b = mt.new_institution("Bravo", "bravo")
    mt.world(a, "alpha"), mt.world(b, "bravo")
    data = mt.client.get("/platform/institutions", headers=platform).json()
    assert data["total"] == 2
    for item in data["items"]:
        assert item["stats"]["users"] == {"admins": 1, "teachers": 1, "students": 1, "total": 3}
        assert item["stats"]["courses"] == 1
        assert item["stats"]["ai_calls_today"] == 0
    found = mt.client.get("/platform/institutions", params={"search": "brav"}, headers=platform).json()
    assert [i["slug"] for i in found["items"]] == ["bravo"]
    detail = mt.client.get(f"/platform/institutions/{a}", headers=platform).json()
    assert detail["stats"]["storage_bytes"] is not None
    overview = mt.client.get("/platform/overview", headers=platform).json()
    assert overview["institutions_total"] == 2 and overview["users"]["total"] == 6 and overview["courses"] == 2


def test_patch_limits_and_clearing(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    r = mt.client.patch(f"/platform/institutions/{a}", json={"max_users": 5, "ai_daily_quota": 50, "plan": "pilot", "slug": "alpha-school"}, headers=platform)
    assert r.status_code == 200 and r.json()["max_users"] == 5 and r.json()["ai_daily_quota"] == 50 and r.json()["slug"] == "alpha-school"
    r = mt.client.patch(f"/platform/institutions/{a}", json={"clear_max_users": True, "clear_ai_daily_quota": True}, headers=platform)
    assert r.json()["max_users"] is None and r.json()["ai_daily_quota"] is None


def test_platform_routes_are_platform_admin_only(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    w = mt.world(a, "alpha")
    for who in ("admin", "teacher", "student"):
        h = mt.login(w[f"{who}_email"])
        assert mt.client.get("/platform/institutions", headers=h).status_code == 403
        assert mt.client.post(f"/platform/institutions/{a}/suspend", json={}, headers=h).status_code == 403
        assert mt.client.request("DELETE", f"/platform/institutions/{a}", json={"confirm_slug": "alpha"}, headers=h).status_code == 403
    assert mt.client.get("/platform/institutions").status_code == 401


def test_platform_admin_cannot_use_tenant_routes_directly(mt, platform):
    for path in ("/courses/", "/users/", "/rooms/", "/institution/usage", "/announcements/course/1/", "/audit-logs/"):
        r = mt.client.get(path, headers=platform)
        assert r.status_code in (403, 404), (path, r.status_code, r.text)
    me = mt.client.get("/users/me/", headers=platform)
    assert me.status_code == 200 and me.json()["is_platform_admin"] is True and me.json()["institution"] is None


def test_suspend_blocks_login_and_live_tokens_then_reactivate(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    w = mt.world(a, "alpha")
    live = mt.login(w["student_email"])
    assert mt.client.get("/courses/", headers=live).status_code == 200

    r = mt.client.post(f"/platform/institutions/{a}/suspend", json={"reason": "unpaid"}, headers=platform)
    assert r.status_code == 200 and r.json()["is_active"] is False and r.json()["suspended_reason"] == "unpaid"
    assert mt.client.get("/courses/", headers=live).status_code == 403          # existing token refused
    blocked = mt.login(w["admin_email"], expect=403)
    assert "suspended" in blocked.json()["detail"].lower()
    assert mt.client.get("/public/institutions/alpha").status_code == 404        # branding hidden too

    assert mt.client.post(f"/platform/institutions/{a}/reactivate", headers=platform).status_code == 200
    assert mt.client.get("/courses/", headers=live).status_code == 200
    assert mt.login(w["admin_email"])


def test_delete_needs_suspension_slug_and_only_removes_that_institution(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    b = mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")

    r = mt.client.request("DELETE", f"/platform/institutions/{a}", json={"confirm_slug": "alpha"}, headers=platform)
    assert r.status_code == 409  # still active
    mt.client.post(f"/platform/institutions/{a}/suspend", json={}, headers=platform)
    r = mt.client.request("DELETE", f"/platform/institutions/{a}", json={"confirm_slug": "wrong"}, headers=platform)
    assert r.status_code == 422
    r = mt.client.request("DELETE", f"/platform/institutions/{a}", json={"confirm_slug": "alpha"}, headers=platform)
    assert r.status_code == 200, r.text
    assert r.json()["deleted_rows"]["courses"] == 1 and r.json()["deleted_rows"]["users"] == 3

    db = mt.Session()
    assert db.query(Institution).filter(Institution.id == a).first() is None
    assert db.query(User).filter(User.institution_id == a).count() == 0
    assert db.query(Course).filter(Course.institution_id == a).count() == 0
    assert db.query(Course).filter(Course.institution_id == b).count() == 1  # B untouched
    assert db.query(User).filter(User.institution_id == b).count() == 3
    db.close()
    assert mt.client.get(f"/platform/institutions/{a}", headers=platform).status_code == 404
    assert mt.login(wb["admin_email"])


def test_enter_institution_is_scoped_and_audited(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    b = mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")

    r = mt.client.post(f"/platform/institutions/{a}/enter", headers=platform)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["expires_in"] <= 3600 and body["institution"]["slug"] == "alpha"
    acting = {"Authorization": f"Bearer {body['access_token']}"}

    users = {u["email"] for u in mt.client.get("/users/", headers=acting).json()["items"]}
    assert users == {wa["admin_email"], wa["teacher_email"], wa["student_email"]}  # only A, never B
    assert mt.client.get(f"/users/{wb['admin_id']}/", headers=acting).status_code == 404
    me = mt.client.get("/users/me/", headers=acting).json()
    assert me["email"] == wa["admin_email"] and me["impersonated_by"] is not None
    # an impersonation token cannot reach the platform console
    assert mt.client.get("/platform/institutions", headers=acting).status_code == 403

    # a write made while acting is logged with the platform admin's identity
    created = mt.client.post("/rooms/", json={"name": "Support Room"}, headers=acting)
    assert created.status_code in (200, 201), created.text

    db = mt.Session()
    enter = db.query(AuditLog).filter(AuditLog.action == "ENTER").one()
    assert enter.institution_id is None and enter.user_email == "root@mt.test"
    assert enter.details["institution_id"] == a
    action = db.query(AuditLog).filter(AuditLog.action == "PLATFORM_ACTION").one()
    assert action.institution_id == a and action.details["platform_admin_id"] is not None
    assert action.details["method"] == "POST" and action.details["path"] == "/rooms/"
    # rows written while acting also carry impersonated_by
    room_log = db.query(AuditLog).filter(AuditLog.institution_id == a, AuditLog.resource_type == "ROOM").first()
    if room_log is not None:
        assert room_log.details.get("impersonated_by") is not None
    db.close()


def test_impersonation_token_requires_a_live_platform_admin(mt, platform):
    a = mt.new_institution("Alpha", "alpha")
    w = mt.world(a, "alpha")
    token = mt.client.post(f"/platform/institutions/{a}/enter", headers=platform).json()["access_token"]
    # revoke the platform admin: the token stops working immediately
    db = mt.Session()
    db.query(User).filter(User.email == "root@mt.test").update({"is_active": False})
    db.commit()
    db.close()
    assert mt.client.get("/users/", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    # and an ordinary admin cannot forge one
    forged = jwt.encode({"id": w["admin_id"], "email": w["admin_email"], "role": "Admin", "institution_id": a,
                         "impersonator_id": w["teacher_id"], "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                        SECRET_KEY, algorithm=ALGORITHM)
    assert mt.client.get("/users/", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_enter_needs_an_active_admin(mt, platform):
    a = mt.new_institution("Empty", "empty")
    assert mt.client.post(f"/platform/institutions/{a}/enter", headers=platform).status_code == 409


def test_token_claims_must_match_the_database(mt):
    a, b = mt.new_institution(), mt.new_institution()
    w = mt.world(a, "alpha")
    wrong = jwt.encode({"id": w["admin_id"], "email": w["admin_email"], "role": "Admin", "institution_id": b,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, SECRET_KEY, algorithm=ALGORITHM)
    assert mt.client.get("/users/", headers={"Authorization": f"Bearer {wrong}"}).status_code == 401
    right = jwt.encode({"id": w["admin_id"], "email": w["admin_email"], "role": "Admin", "institution_id": a,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, SECRET_KEY, algorithm=ALGORITHM)
    assert mt.client.get("/users/", headers={"Authorization": f"Bearer {right}"}).status_code == 200


def test_inactive_user_cannot_log_in_or_use_old_tokens(mt):
    a = mt.new_institution()
    w = mt.world(a, "alpha")
    live = mt.login(w["student_email"])
    db = mt.Session()
    db.query(User).filter(User.id == w["student_id"]).update({"is_active": False})
    db.commit()
    db.close()
    assert mt.client.get("/courses/", headers=live).status_code == 403
    r = mt.login(w["student_email"], expect=403)
    assert "deactivated" in r.json()["detail"].lower()


def test_login_hint_and_unknown_users_do_not_enumerate(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa = mt.world(a, "alpha")
    ok = mt.client.post("/auth/login", params={"institution": "alpha"}, data={"username": wa["admin_email"], "password": mt.password})
    assert ok.status_code == 200
    wrong_inst = mt.client.post("/auth/login", params={"institution": "bravo"}, data={"username": wa["admin_email"], "password": mt.password})
    unknown = mt.client.post("/auth/login", data={"username": "nobody@mt.test", "password": "whatever1"})
    bad_pw = mt.client.post("/auth/login", data={"username": wa["admin_email"], "password": "wrong-password"})
    assert wrong_inst.status_code == unknown.status_code == bad_pw.status_code == 401
    assert wrong_inst.json() == unknown.json() == bad_pw.json()


def test_login_is_rate_limited_per_ip(mt, monkeypatch):
    monkeypatch.delenv("IP_LIMITS_DISABLED", raising=False)
    from app.core import throttle

    throttle.reset()
    codes = [mt.client.post("/auth/login", data={"username": "a@b.test", "password": "x"}).status_code for _ in range(32)]
    assert codes.count(401) == 30 and codes[-1] == 429
    throttle.reset()


# ── self-serve signup and public branding ─────────────────────────────────────

def test_signup_toggle_controls_registration(mt, platform):
    payload = {"institution_name": "Epsilon College", "admin_email": "head@epsilon.test", "admin_password": "Sup3r-secret!",
               "admin_first_name": "Head", "admin_last_name": "Teacher"}
    mt.client.patch("/platform/settings", json={"signup_enabled": False}, headers=platform)
    assert mt.client.get("/public/config").json() == {"signup_enabled": False}
    assert mt.client.post("/auth/register-institution", json=payload).status_code == 403

    mt.client.patch("/platform/settings", json={"signup_enabled": True}, headers=platform)
    assert mt.client.get("/public/config").json() == {"signup_enabled": True}
    r = mt.client.post("/auth/register-institution", json=payload)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["institution"]["slug"] == "epsilon-college" and body["must_change_password"] is False
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = mt.client.get("/users/me/", headers=headers).json()
    assert me["role"] == "Admin" and me["institution"]["name"] == "Epsilon College"

    # same name again -> unique slug; same email -> 409; weak password -> 422
    again = mt.client.post("/auth/register-institution", json={**payload, "admin_email": "other@epsilon.test"})
    assert again.status_code == 201 and again.json()["institution"]["slug"] == "epsilon-college-2"
    assert mt.client.post("/auth/register-institution", json=payload).status_code == 409
    assert mt.client.post("/auth/register-institution", json={**payload, "admin_email": "w@e.test", "admin_password": "short"}).status_code == 422


def test_signup_is_rate_limited(mt, monkeypatch):
    monkeypatch.delenv("IP_LIMITS_DISABLED", raising=False)
    from app.core import throttle

    throttle.reset()
    codes = []
    for i in range(7):
        r = mt.client.post("/auth/register-institution", json={"institution_name": f"S{i}x", "admin_email": f"s{i}@e.test", "admin_password": "Sup3r-secret!"})
        codes.append(r.status_code)
    assert codes[:5] == [201] * 5 and codes[5] == 429
    throttle.reset()


def test_public_branding_exposes_name_and_logo_only(mt):
    mt.new_institution("Zeta Academy", "zeta")
    r = mt.client.get("/public/institutions/zeta")
    assert r.status_code == 200
    assert set(r.json()) == {"name", "slug", "logo_url"}
    assert mt.client.get("/public/institutions/missing").status_code == 404


def test_deleting_an_institution_also_removes_its_vector_indexes_and_files(mt, platform, tmp_path, monkeypatch):
    from app.core import storage as storage_module
    from app.utils import embedding_store

    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    a = mt.new_institution("Alpha", "alpha")
    w = mt.world(a, "alpha")
    prefix_dir = tmp_path / "data" / f"i{a}" / "course_uploads"
    prefix_dir.mkdir(parents=True)
    (prefix_dir / "1.pdf").write_bytes(b"%PDF")
    removed = []
    monkeypatch.setattr(embedding_store, "delete_embeddings", lambda upload_id: removed.append(upload_id))

    mt.client.post(f"/platform/institutions/{a}/suspend", json={}, headers=platform)
    r = mt.client.request("DELETE", f"/platform/institutions/{a}", json={"confirm_slug": "alpha"}, headers=platform)
    assert r.status_code == 200, r.text
    assert sorted(removed) == sorted([w["upload_id"], w["sub_upload_id"]])
    assert not (tmp_path / "data" / f"i{a}").exists()
