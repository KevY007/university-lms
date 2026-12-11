"""Institution admin controls: members, invites, CSV import/export, settings, logo, AI gates."""
import csv
import io
import struct
import zlib
from datetime import datetime, timedelta, timezone

import pytest

from app.models.course import Course
from app.models.institution import AiUsage, Institution, UserInvite
from app.models.user import User


@pytest.fixture
def inst(mt):
    a = mt.new_institution("Alpha", "alpha")
    w = mt.world(a, "alpha")
    return mt, a, w, mt.login(w["admin_email"])


def _png() -> bytes:
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"\x00\xff\x00\x00"
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _users(mt, headers, **params):
    return mt.client.get("/users/", params=params, headers=headers).json()


# ── members ───────────────────────────────────────────────────────────────────

def test_create_member_with_temp_password_forces_change(inst):
    mt, a, w, admin = inst
    r = mt.client.post("/users/", json={"email": "New.Teacher@Alpha.test", "first_name": "New", "role": "Faculty"}, headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "new.teacher@alpha.test" and body["role"] == "Faculty" and body["must_change_password"] is True
    assert len(body["temporary_password"]) >= 8
    login = mt.client.post("/auth/login", data={"username": "NEW.teacher@alpha.test", "password": body["temporary_password"]})
    assert login.status_code == 200 and login.json()["must_change_password"] is True


def test_create_member_with_explicit_password_and_validation(inst):
    mt, a, w, admin = inst
    ok = mt.client.post("/users/", json={"email": "s1@alpha.test", "password": "Goodpass123", "role": "Student"}, headers=admin)
    assert ok.status_code == 200 and ok.json()["temporary_password"] is None and ok.json()["must_change_password"] is False
    assert mt.client.post("/users/", json={"email": "s1@alpha.test", "password": "Goodpass123"}, headers=admin).status_code == 409
    assert mt.client.post("/users/", json={"email": "s2@alpha.test", "password": "short"}, headers=admin).status_code == 422
    assert mt.client.post("/users/", json={"email": "not-an-email"}, headers=admin).status_code == 422


def test_email_is_unique_across_institutions(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    admin_b = mt.login(wb["admin_email"])
    r = mt.client.post("/users/", json={"email": wa["student_email"].upper(), "password": "Goodpass123"}, headers=admin_b)
    assert r.status_code == 409


def test_member_listing_search_filter_sort_and_pagination(inst):
    mt, a, w, admin = inst
    for i, role in enumerate(["Student", "Student", "Faculty"]):
        mt.client.post("/users/", json={"email": f"p{i}@alpha.test", "first_name": f"Person{i}", "last_name": "Zed", "password": "Goodpass123", "role": role}, headers=admin)
    everyone = _users(mt, admin, size=50)
    assert everyone["total"] == 6 and everyone["active_count"] == 6 and everyone["inactive_count"] == 0
    assert _users(mt, admin, search="person1")["total"] == 1
    assert _users(mt, admin, search="zed")["total"] == 3
    assert _users(mt, admin, role="Faculty")["total"] == 2
    assert _users(mt, admin, role="teacher")["total"] == 2          # alias accepted
    emails = [u["email"] for u in _users(mt, admin, sort="email", order="asc", size=50)["items"]]
    assert emails == sorted(emails)
    page2 = _users(mt, admin, page=2, size=4, sort="email", order="asc")
    assert len(page2["items"]) == 2 and page2["total"] == 6
    assert mt.client.get("/users/", params={"sort": "bogus"}, headers=admin).status_code == 422
    assert mt.client.get("/users/", params={"status": "bogus"}, headers=admin).status_code == 422


def test_non_admins_cannot_manage_members(inst):
    mt, a, w, admin = inst
    for who in ("teacher", "student"):
        h = mt.login(w[f"{who}_email"])
        assert mt.client.get("/users/", headers=h).status_code == 403
        assert mt.client.post("/users/", json={"email": "x@alpha.test"}, headers=h).status_code == 403
        assert mt.client.patch(f"/users/{w['student_id']}/", json={"role": "Admin"}, headers=h).status_code == 403
        assert mt.client.post(f"/users/{w['student_id']}/reset-password/", headers=h).status_code == 403
        assert mt.client.post("/users/invites/", json={"email": "x@alpha.test"}, headers=h).status_code == 403
        assert mt.client.get("/institution/usage", headers=h).status_code == 403


def test_role_changes_and_deactivate_reactivate(inst):
    mt, a, w, admin = inst
    r = mt.client.patch(f"/users/{w['student_id']}/", json={"role": "Faculty", "first_name": "Renamed"}, headers=admin)
    assert r.status_code == 200 and r.json()["role"] == "Faculty" and r.json()["first_name"] == "Renamed"
    off = mt.client.post(f"/users/{w['teacher_id']}/deactivate/", headers=admin)
    assert off.status_code == 200 and off.json()["is_active"] is False
    assert _users(mt, admin, status="inactive")["total"] == 1
    mt.login(w["teacher_email"], expect=403)
    on = mt.client.post(f"/users/{w['teacher_id']}/reactivate/", headers=admin)
    assert on.json()["is_active"] is True and mt.login(w["teacher_email"])


def test_last_admin_cannot_be_removed_but_a_second_admin_unlocks_it(inst):
    mt, a, w, admin = inst
    # the only admin can neither demote, deactivate nor delete themselves ...
    assert mt.client.patch(f"/users/{w['admin_id']}/", json={"role": "Faculty"}, headers=admin).status_code == 409
    assert mt.client.post(f"/users/{w['admin_id']}/deactivate/", headers=admin).status_code == 409
    assert mt.client.delete(f"/users/{w['admin_id']}/", headers=admin).status_code == 409
    # ... promote someone else, then the original admin can be demoted by the new one
    mt.client.patch(f"/users/{w['teacher_id']}/", json={"role": "Admin"}, headers=admin)
    second = mt.login(w["teacher_email"])
    # self-service guards still apply to the second admin
    assert mt.client.patch(f"/users/{w['teacher_id']}/", json={"role": "Student"}, headers=second).status_code == 409
    assert mt.client.post(f"/users/{w['teacher_id']}/deactivate/", headers=second).status_code == 409
    demote = mt.client.patch(f"/users/{w['admin_id']}/", json={"role": "Student"}, headers=second)
    assert demote.status_code == 200
    # now the second admin is the last one and is protected from other admins' mistakes too
    assert mt.client.post(f"/users/{w['teacher_id']}/deactivate/", headers=second).status_code == 409


def test_last_admin_guard_ignores_other_institutions_admins(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    extra = mt.add_user(a, "second@alpha.test", "ADMIN")
    admin_a = mt.login(wa["admin_email"])
    # B also has an admin, but that must not count for A
    assert mt.client.post(f"/users/{extra}/deactivate/", headers=admin_a).status_code == 200
    assert mt.client.post(f"/users/{wa['admin_id']}/deactivate/", headers=admin_a).status_code == 409


def test_reset_password_returns_one_time_temp_and_forces_change(inst):
    mt, a, w, admin = inst
    r = mt.client.post(f"/users/{w['student_id']}/reset-password/", headers=admin)
    assert r.status_code == 200
    temp = r.json()["temporary_password"]
    mt.login(w["student_email"], expect=401)  # old password no longer works
    login = mt.client.post("/auth/login", data={"username": w["student_email"], "password": temp})
    assert login.status_code == 200 and login.json()["must_change_password"] is True


def test_delete_member_only_without_data(inst):
    mt, a, w, admin = inst
    clean = mt.client.post("/users/", json={"email": "clean@alpha.test", "password": "Goodpass123"}, headers=admin).json()["id"]
    assert mt.client.delete(f"/users/{clean}/", headers=admin).status_code == 200
    assert mt.client.get(f"/users/{clean}/", headers=admin).status_code == 404
    busy = mt.client.delete(f"/users/{w['student_id']}/", headers=admin)   # has an enrolment, submissions ...
    assert busy.status_code == 409 and "Deactivate" in busy.json()["detail"]
    teacher = mt.client.delete(f"/users/{w['teacher_id']}/", headers=admin)  # teaches a course
    assert teacher.status_code == 409


def test_max_users_limit_blocks_creation_invites_and_import(inst):
    mt, a, w, admin = inst
    db = mt.Session()
    db.query(Institution).filter(Institution.id == a).update({"max_users": 3})
    db.commit()
    db.close()
    assert mt.client.post("/users/", json={"email": "x@alpha.test", "password": "Goodpass123"}, headers=admin).status_code == 409
    assert mt.client.post("/users/invites/", json={"email": "y@alpha.test"}, headers=admin).status_code == 409
    csv_bytes = b"email,role\nz@alpha.test,Student\n"
    imp = mt.client.post("/users/import/", files={"file": ("u.csv", csv_bytes, "text/csv")}, data={"dry_run": "true"}, headers=admin)
    assert imp.json()["errors"] == 1 and "limit" in imp.json()["rows"][0]["errors"][0]


def test_users_and_profile_self_service(inst):
    mt, a, w, admin = inst
    student = mt.login(w["student_email"])
    upd = mt.client.patch("/users/me/", json={"first_name": " Nova ", "last_name": ""}, headers=student)
    assert upd.status_code == 200 and upd.json()["first_name"] == "Nova" and upd.json()["last_name"] is None
    assert mt.client.patch("/users/me/", json={"first_name": "x" * 60}, headers=student).status_code == 422
    # role / institution cannot be changed through the self-service route
    mt.client.patch("/users/me/", json={"role": "Admin", "institution_id": 999}, headers=student)
    me = mt.client.get("/users/me/", headers=student).json()
    assert me["role"] == "Student" and me["institution_id"] == a


def test_change_password_rules(inst):
    mt, a, w, admin = inst
    h = mt.login(w["student_email"])
    def change(cur, new): return mt.client.post("/auth/change-password", json={"current_password": cur, "new_password": new}, headers=h)
    assert change("wrong-password", "Another-pass1").status_code == 400
    assert change(mt.password, "short").status_code == 422
    assert change(mt.password, mt.password).status_code == 422
    assert change(mt.password, "Another-pass1").status_code == 200
    mt.login(w["student_email"], expect=401)
    assert mt.login(w["student_email"], password="Another-pass1")


# ── invites ───────────────────────────────────────────────────────────────────

def _invite(mt, admin, email="invitee@alpha.test", role="Faculty"):
    r = mt.client.post("/users/invites/", json={"email": email, "role": role, "first_name": "Inv"}, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()


def test_invite_accept_creates_user_once(inst):
    mt, a, w, admin = inst
    inv = _invite(mt, admin)
    assert inv["invite"]["status"] == "pending" and inv["accept_path"].endswith(inv["token"])
    assert "token_hash" not in str(inv)
    listed = mt.client.get("/users/invites/", headers=admin).json()
    assert [i["email"] for i in listed] == ["invitee@alpha.test"]

    weak = mt.client.post("/auth/accept-invite", json={"token": inv["token"], "password": "short"})
    assert weak.status_code == 422
    ok = mt.client.post("/auth/accept-invite", json={"token": inv["token"], "password": "Goodpass123", "last_name": "Person"})
    assert ok.status_code == 200, ok.text
    headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    me = mt.client.get("/users/me/", headers=headers).json()
    assert me["email"] == "invitee@alpha.test" and me["role"] == "Faculty" and me["institution_id"] == a and me["last_name"] == "Person"

    reuse = mt.client.post("/auth/accept-invite", json={"token": inv["token"], "password": "Goodpass123"})
    assert reuse.status_code == 400
    assert mt.client.get("/users/invites/", params={"status": "accepted"}, headers=admin).json()[0]["status"] == "accepted"


def test_invite_expiry_revocation_and_bad_tokens(inst):
    mt, a, w, admin = inst
    expired = _invite(mt, admin, "late@alpha.test")
    db = mt.Session()
    db.query(UserInvite).filter(UserInvite.email == "late@alpha.test").update({"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)})
    db.commit()
    db.close()
    r = mt.client.post("/auth/accept-invite", json={"token": expired["token"], "password": "Goodpass123"})
    assert r.status_code == 400 and "expired" in r.json()["detail"]
    assert mt.client.get("/users/invites/", params={"status": "expired"}, headers=admin).json()[0]["email"] == "late@alpha.test"

    revoked = _invite(mt, admin, "gone@alpha.test")
    assert mt.client.delete(f"/users/invites/{revoked['invite']['id']}/", headers=admin).status_code == 200
    assert mt.client.post("/auth/accept-invite", json={"token": revoked["token"], "password": "Goodpass123"}).status_code == 400
    assert mt.client.post("/auth/accept-invite", json={"token": "totally-made-up", "password": "Goodpass123"}).status_code == 400


def test_invite_for_existing_email_is_refused_and_invites_are_per_institution(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    admin_a, admin_b = mt.login(wa["admin_email"]), mt.login(wb["admin_email"])
    assert mt.client.post("/users/invites/", json={"email": wb["student_email"]}, headers=admin_a).status_code == 409
    inv = _invite(mt, admin_a, "only-a@alpha.test")
    assert mt.client.get("/users/invites/", headers=admin_b).json() == []
    assert mt.client.delete(f"/users/invites/{inv['invite']['id']}/", headers=admin_b).status_code == 404
    # an invite can't be used to take a role in a suspended institution
    db = mt.Session()
    db.query(Institution).filter(Institution.id == a).update({"is_active": False})
    db.commit()
    db.close()
    assert mt.client.post("/auth/accept-invite", json={"token": inv["token"], "password": "Goodpass123"}).status_code == 403


# ── CSV import ────────────────────────────────────────────────────────────────

def _import(mt, admin, text, dry_run=False):
    return mt.client.post("/users/import/", files={"file": ("users.csv", text.encode("utf-8"), "text/csv")},
                          data={"dry_run": "true" if dry_run else "false"}, headers=admin)


def test_import_dry_run_writes_nothing_then_real_import_creates_and_enrols(inst):
    mt, a, w, admin = inst
    text = (
        "email,first_name,last_name,role,courses\n"
        "ana@alpha.test,Ana,Khan,Student,zz-alpha-course\n"
        "bo@alpha.test,Bo,Lee,teacher,\n"
        "bad-email,X,Y,Student,\n"
        f"{w['student_email']},Dup,Licate,Student,\n"
        "cy@alpha.test,Cy,Roe,Wizard,\n"
        "di@alpha.test,Di,Fox,Student,No Such Course\n"
    )
    dry = _import(mt, admin, text, dry_run=True).json()
    assert dry["dry_run"] is True and dry["total_rows"] == 6
    assert (dry["created"], dry["skipped"], dry["errors"]) == (2, 1, 3)
    db = mt.Session()
    assert db.query(User).filter(User.email.in_(["ana@alpha.test", "bo@alpha.test"])).count() == 0
    db.close()

    real = _import(mt, admin, text).json()
    assert (real["created"], real["skipped"], real["errors"]) == (2, 1, 3)
    by_email = {r["email"]: r for r in real["rows"]}
    assert by_email["ana@alpha.test"]["enrolled"] == ["zz-alpha-course"] and by_email["ana@alpha.test"]["temporary_password"]
    assert by_email["bad-email"]["status"] == "error" and by_email[w["student_email"]]["status"] == "skipped"
    assert "Unknown role" in " ".join(by_email["cy@alpha.test"]["errors"]) and "not found" in " ".join(by_email["di@alpha.test"]["errors"])
    login = mt.client.post("/auth/login", data={"username": "bo@alpha.test", "password": by_email["bo@alpha.test"]["temporary_password"]})
    assert login.status_code == 200 and login.json()["must_change_password"] is True
    db = mt.Session()
    bo = db.query(User).filter(User.email == "bo@alpha.test").one()
    assert bo.role.value == "Faculty" and bo.institution_id == a
    db.close()
    # re-importing the same file is idempotent
    again = _import(mt, admin, text).json()
    assert again["created"] == 0 and again["skipped"] == 3


def test_import_cannot_enrol_into_another_institutions_course(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    admin_a = mt.login(wa["admin_email"])
    res = _import(mt, admin_a, f"email,courses\nnew@alpha.test,{wb['mark']}-course\n").json()
    assert res["errors"] == 1 and "not found" in res["rows"][0]["errors"][0]


def test_import_input_limits(inst):
    mt, a, w, admin = inst
    assert _import(mt, admin, "name\nx\n").status_code == 422                       # no email column
    assert _import(mt, admin, "").status_code == 422                                # empty
    many = "email\n" + "".join(f"u{i}@alpha.test\n" for i in range(1001))
    assert _import(mt, admin, many).status_code == 413
    big = mt.client.post("/users/import/", files={"file": ("u.csv", b"email\n" + b"a" * 1_100_000, "text/csv")}, headers=admin)
    assert big.status_code == 413
    assert mt.client.post("/users/import/", files={"file": ("u.csv", b"\xff\xfe\x00bad", "text/csv")}, headers=admin).status_code == 422


# ── exports ───────────────────────────────────────────────────────────────────

def _rows(resp):
    return list(csv.reader(io.StringIO(resp.text)))


def test_exports_contain_only_own_institution_and_escape_formulas(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    admin_a = mt.login(wa["admin_email"])
    mt.client.post("/users/", json={"email": "evil@alpha.test", "password": "Goodpass123", "first_name": "=HYPERLINK(\"http://x\")", "last_name": "+cmd|' /C calc'!A0"}, headers=admin_a)

    users = mt.client.get("/institution/exports/users.csv", headers=admin_a)
    assert users.status_code == 200 and users.headers["content-type"].startswith("text/csv")
    assert 'attachment; filename="users-' in users.headers["content-disposition"]
    rows = _rows(users)
    assert rows[0][:3] == ["id", "email", "first_name"]
    text = users.text
    assert wb["mark"] not in text and wa["admin_email"] in text
    evil = next(r for r in rows if r[1] == "evil@alpha.test")
    assert evil[2].startswith("'=") and evil[3].startswith("'+")     # formulas neutralised

    for name, header in (("enrolments", "course_id"), ("grades", "course"), ("audit-log", "created_at")):
        resp = mt.client.get(f"/institution/exports/{name}.csv", headers=admin_a)
        assert resp.status_code == 200 and _rows(resp)[0][0] == header
        assert wb["mark"] not in resp.text
    assert wa["student_email"] in mt.client.get("/institution/exports/enrolments.csv", headers=admin_a).text
    assert mt.client.get("/institution/exports/passwords.csv", headers=admin_a).status_code == 404
    assert mt.client.get("/institution/exports/users.csv", headers=mt.login(wa["teacher_email"])).status_code == 403


def test_csv_safe_escapes_all_formula_prefixes():
    from app.api.functions.members import csv_safe

    for prefix in "=+-@\t\r":
        assert csv_safe(prefix + "x").startswith("'")
    assert csv_safe("plain") == "plain" and csv_safe(None) == "" and csv_safe(12) == "12"


# ── profile, branding, settings, usage ───────────────────────────────────────

def test_profile_read_by_any_member_update_by_admin(inst):
    mt, a, w, admin = inst
    student = mt.login(w["student_email"])
    assert mt.client.get("/institution", headers=student).json()["name"] == "Alpha"
    assert mt.client.patch("/institution", json={"name": "Hacked"}, headers=student).status_code == 403
    r = mt.client.patch("/institution", json={"name": "Alpha Academy", "timezone": "Asia/Karachi", "contact_email": "Office@Alpha.test"}, headers=admin)
    assert r.status_code == 200 and r.json()["name"] == "Alpha Academy" and r.json()["contact_email"] == "office@alpha.test"
    assert r.json()["slug"] == "alpha"           # slug is platform-controlled
    assert mt.client.patch("/institution", json={"name": "x"}, headers=admin).status_code == 422
    assert mt.client.patch("/institution", json={"contact_email": "nope"}, headers=admin).status_code == 422


def test_logo_upload_serve_replace_delete(inst, tmp_path, monkeypatch):
    from app.core import storage as storage_module

    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    mt, a, w, admin = inst
    up = mt.client.post("/institution/logo", files={"file": ("logo.png", _png(), "image/png")}, headers=admin)
    assert up.status_code == 200, up.text
    url = up.json()["logo_url"]
    assert url.startswith("/public/institutions/alpha/logo?v=")
    assert (tmp_path / f"i{a}" / "branding" / "logo.png").exists()

    served = mt.client.get("/public/institutions/alpha/logo")
    assert served.status_code == 200 and served.headers["content-type"] == "image/png" and served.content == _png()
    assert mt.client.get("/public/institutions/alpha").json()["logo_url"] == url
    assert mt.client.get("/users/me/", headers=mt.login(w["student_email"])).json()["institution"]["logo_url"] == url

    assert mt.client.post("/institution/logo", files={"file": ("x.svg", b"<svg onload=alert(1)/>", "image/svg+xml")}, headers=admin).status_code == 415
    assert mt.client.post("/institution/logo", files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * 1_100_000, "image/png")}, headers=admin).status_code == 413
    assert mt.client.post("/institution/logo", files={"file": ("l.png", _png(), "image/png")}, headers=mt.login(w["student_email"])).status_code == 403

    gone = mt.client.delete("/institution/logo", headers=admin)
    assert gone.status_code == 200 and gone.json()["logo_url"] is None
    assert not (tmp_path / f"i{a}" / "branding" / "logo.png").exists()
    assert mt.client.get("/public/institutions/alpha/logo").status_code == 404


def test_logos_are_per_institution(mt, tmp_path, monkeypatch):
    from app.core import storage as storage_module

    monkeypatch.setattr(storage_module, "_provider", storage_module.LocalStorageProvider(tmp_path))
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    mt.client.post("/institution/logo", files={"file": ("l.png", _png(), "image/png")}, headers=mt.login(wa["admin_email"]))
    assert mt.client.get("/public/institutions/alpha/logo").status_code == 200
    assert mt.client.get("/public/institutions/bravo/logo").status_code == 404
    assert mt.client.get("/users/me/", headers=mt.login(wb["admin_email"])).json()["institution"]["logo_url"] is None


def test_settings_semester_and_ai_switch(inst):
    mt, a, w, admin = inst
    s = mt.client.get("/institution/settings", headers=admin).json()
    assert s["profile"]["slug"] == "alpha" and s["ai"]["enabled"] is True and s["ai"]["used_today"] == 0
    assert s["semester"]["current_semester"] == "Fall" and s["semester"]["is_self_registration_open"] is True
    assert s["limits"] == {"max_users": None, "plan": "free"}

    r = mt.client.patch("/institution/settings", json={"ai_enabled": False, "semester": {"is_self_registration_open": False, "current_year": 2027, "current_semester": "Spring"}}, headers=admin)
    assert r.status_code == 200
    assert r.json()["ai"]["enabled"] is False and r.json()["semester"] == {"current_semester": "Spring", "current_year": 2027, "is_self_registration_open": False}
    # the legacy endpoint reads the same per-institution row
    assert mt.client.get("/courses/semester/current/", headers=admin).json()["current_semester"] == "Spring"
    assert mt.client.patch("/institution/settings", json={"semester": {"current_semester": "Winter"}}, headers=admin).status_code == 422
    assert mt.client.patch("/institution/settings", json={"semester": {"current_year": 1900}}, headers=admin).status_code == 422
    assert mt.client.get("/institution/settings", headers=mt.login(w["teacher_email"])).status_code == 403

    adv = mt.client.post("/institution/settings/semester/advance", headers=admin)
    assert adv.status_code == 200 and adv.json()["new_semester"] == "Summer"


def test_semester_config_is_per_institution(mt):
    a, b = mt.new_institution("Alpha", "alpha"), mt.new_institution("Bravo", "bravo")
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")
    admin_a, admin_b = mt.login(wa["admin_email"]), mt.login(wb["admin_email"])
    mt.client.patch("/institution/settings", json={"semester": {"is_self_registration_open": False}}, headers=admin_a)
    assert mt.client.get("/courses/semester/current/", headers=admin_a).json()["is_self_registration_open"] is False
    assert mt.client.get("/courses/semester/current/", headers=admin_b).json()["is_self_registration_open"] is True
    # advancing A's semester must not deactivate B's courses
    mt.client.post("/institution/settings/semester/advance", headers=admin_a)
    db = mt.Session()
    states = {c.institution_id: c.is_active for c in db.query(Course).all()}
    db.close()
    assert states == {a: False, b: True}


def test_usage_overview(inst):
    mt, a, w, admin = inst
    db = mt.Session()
    db.add(AiUsage(institution_id=a, user_id=w["teacher_id"], task="chat", model="groq:test"))
    db.add(AiUsage(institution_id=a, user_id=w["teacher_id"], task="generation", model="gemini:test"))
    db.commit()
    db.close()
    u = mt.client.get("/institution/usage", headers=admin).json()
    assert u["users"] == {"admins": 1, "teachers": 1, "students": 1, "total": 3}
    assert u["courses"] == 1 and u["inactive_users"] == 0 and u["storage_bytes"] == 0
    assert u["ai"]["used_today"] == 2 and u["ai_calls_this_month"] == 2 and u["ai"]["remaining_today"] is None
