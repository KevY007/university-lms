"""``users.last_login_at`` is stamped by every way of starting or continuing a session."""
from datetime import datetime, timezone

from sqlalchemy import select

from app.models.user import User


def _last_login(mt, email):
    db = mt.Session()
    try:
        return db.execute(select(User.last_login_at).where(User.email == email)).scalar()
    finally:
        db.close()


def test_password_login_sets_last_login(mt):
    inst = mt.new_institution("Alpha", "alpha")
    mt.add_user(inst, "ll-a@ins.test", "ADMIN")
    assert _last_login(mt, "ll-a@ins.test") is None
    mt.login("ll-a@ins.test")
    assert _last_login(mt, "ll-a@ins.test") is not None


def test_accept_invite_sets_last_login_and_me_shows_it(mt):
    inst = mt.new_institution("Alpha", "alpha")
    mt.add_user(inst, "ll-admin@ins.test", "ADMIN")
    head = mt.login("ll-admin@ins.test")
    inv = mt.client.post("/users/invites/", json={"email": "ll-new@ins.test", "role": "Student"}, headers=head)
    assert inv.status_code == 201, inv.text
    token = inv.json()["token"]
    assert _last_login(mt, "ll-new@ins.test") is None
    accepted = mt.client.post("/auth/accept-invite", json={"token": token, "password": "Newpass123!"})
    assert accepted.status_code == 200, accepted.text
    assert _last_login(mt, "ll-new@ins.test") is not None
    me = mt.client.get("/users/me/", headers={"Authorization": f"Bearer {accepted.json()['access_token']}"}).json()
    assert me["last_login_at"] is not None


def test_signup_sets_last_login(mt):
    r = mt.client.post("/auth/register-institution", json={
        "institution_name": "Fresh School", "admin_email": "ll-signup@ins.test", "admin_password": "Signup123!",
        "admin_first_name": "Fiona", "admin_last_name": "Fresh",
    })
    assert r.status_code == 201, r.text
    assert _last_login(mt, "ll-signup@ins.test") is not None
    me = mt.client.get("/users/me/", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["last_login_at"] is not None


def test_refresh_updates_last_login(mt):
    inst = mt.new_institution("Alpha", "alpha")
    mt.add_user(inst, "ll-r@ins.test", "STUDENT")
    login = mt.client.post("/auth/login", data={"username": "ll-r@ins.test", "password": mt.password}).json()
    s = mt.Session()
    s.query(User).filter(User.email == "ll-r@ins.test").update({"last_login_at": datetime(2020, 1, 1, tzinfo=timezone.utc)})
    s.commit()
    s.close()
    r = mt.client.post("/auth/refresh", params={"refresh_token": login["refresh_token"]})
    assert r.status_code == 200, r.text
    stamped = _last_login(mt, "ll-r@ins.test")
    assert stamped is not None and stamped.year >= 2026


def test_failed_login_does_not_stamp(mt):
    inst = mt.new_institution("Alpha", "alpha")
    mt.add_user(inst, "ll-f@ins.test", "STUDENT")
    mt.login("ll-f@ins.test", password="wrong-password", expect=401)
    assert _last_login(mt, "ll-f@ins.test") is None
