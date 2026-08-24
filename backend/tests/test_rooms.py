"""Room registry tests: CRUD + permissions, availability, occupancy, and
course-schedule integration (FK linking, clash rejection, rename cascade).
"""

import pytest
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SEM = {"semester": "Spring", "year": 2030}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _make_user(db, email, role):
    from app.models.user import User
    u = User(email=email, password=pwd_context.hash("pass12345"), role=role)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _headers(client, email):
    resp = client.post("/auth/login", data={"username": email, "password": "pass12345"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def admin_headers(client, test_db):
    _make_user(test_db, "admin@rooms.test", "ADMIN")
    return _headers(client, "admin@rooms.test")


@pytest.fixture
def faculty(test_db):
    return _make_user(test_db, "prof@rooms.test", "FACULTY")


@pytest.fixture
def student_headers(client, test_db):
    _make_user(test_db, "kid@rooms.test", "STUDENT")
    return _headers(client, "kid@rooms.test")


def _create_room(client, headers, name, **extra):
    resp = client.post("/rooms/", json={"name": name, **extra}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_course(client, headers, name, instructor_id, schedules, **extra):
    payload = {"name": name, "instructor_id": instructor_id, "schedules": schedules, **SEM, **extra}
    return client.post("/courses/", json=payload, headers=headers)


# ── CRUD + permissions ───────────────────────────────────────────────────────

def test_admin_creates_room_and_duplicate_rejected(client, admin_headers):
    room = _create_room(client, admin_headers, "CS-201", building="CS Block", capacity=40, room_type="lab")
    assert room["name"] == "CS-201" and room["room_type"] == "lab" and room["is_active"] is True

    dup = client.post("/rooms/", json={"name": "cs-201"}, headers=admin_headers)
    assert dup.status_code == 409


def test_invalid_room_type_rejected(client, admin_headers):
    resp = client.post("/rooms/", json={"name": "X-1", "room_type": "swimming-pool"}, headers=admin_headers)
    assert resp.status_code == 400


def test_non_admin_cannot_write_rooms(client, admin_headers, student_headers):
    room = _create_room(client, admin_headers, "R-1")
    assert client.post("/rooms/", json={"name": "R-2"}, headers=student_headers).status_code == 403
    assert client.patch(f"/rooms/{room['id']}/", json={"name": "R-9"}, headers=student_headers).status_code == 403
    assert client.delete(f"/rooms/{room['id']}/", headers=student_headers).status_code == 403


def test_anyone_authenticated_can_list_rooms(client, admin_headers, student_headers):
    _create_room(client, admin_headers, "L-10")
    resp = client.get("/rooms/", headers=student_headers, params=SEM)
    assert resp.status_code == 200
    assert [r["name"] for r in resp.json()["items"]] == ["L-10"]


def test_delete_unused_room_ok(client, admin_headers):
    room = _create_room(client, admin_headers, "TMP-1")
    assert client.delete(f"/rooms/{room['id']}/", headers=admin_headers).status_code == 200
    assert client.get(f"/rooms/{room['id']}/", headers=admin_headers).status_code == 404


# ── Course integration ───────────────────────────────────────────────────────

def test_course_schedule_links_room_by_id(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "CS-301")
    resp = _create_course(
        client, admin_headers, "Algo", faculty.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 200, resp.text
    slot = resp.json()["schedules"][0]
    assert slot["room_id"] == room["id"]
    assert slot["room_number"] == "CS-301"


def test_course_schedule_links_room_by_name_case_insensitive(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "CS-302")
    resp = _create_course(
        client, admin_headers, "DB", faculty.id,
        [{"day": "Tue", "room_number": "cs-302", "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 200, resp.text
    slot = resp.json()["schedules"][0]
    assert slot["room_id"] == room["id"]
    assert slot["room_number"] == "CS-302"  # canonicalized


def test_course_with_unknown_room_id_404(client, admin_headers, faculty):
    resp = _create_course(
        client, admin_headers, "Ghost", faculty.id,
        [{"day": "Mon", "room_id": 9999, "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 404


def test_course_with_deactivated_room_rejected(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "OLD-1")
    client.patch(f"/rooms/{room['id']}/", json={"is_active": False}, headers=admin_headers)
    resp = _create_course(
        client, admin_headers, "Retro", faculty.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 400
    assert "deactivated" in resp.json()["detail"].lower()


def test_unregistered_room_name_rejected(client, admin_headers, faculty):
    """Rooms are registry-only: a name with no registry match is a 400."""
    resp = _create_course(
        client, admin_headers, "Legacy", faculty.id,
        [{"day": "Wed", "room_number": "Portable-7", "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 400
    assert "not in the room registry" in resp.json()["detail"]


def test_slot_without_any_room_still_allowed(client, admin_headers, faculty):
    """A schedule slot may omit the room entirely (online / TBD sessions)."""
    resp = _create_course(
        client, admin_headers, "Roomless", faculty.id,
        [{"day": "Wed", "schedule_time": "09:00-10:30"}],
    )
    assert resp.status_code == 200, resp.text
    slot = resp.json()["schedules"][0]
    assert slot["room_id"] is None and slot["room_number"] is None


def test_room_double_booking_rejected(client, admin_headers, faculty, test_db):
    other = _make_user(test_db, "prof2@rooms.test", "FACULTY")
    room = _create_room(client, admin_headers, "CS-401")
    ok = _create_course(
        client, admin_headers, "ML", faculty.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-11:00"}],
    )
    assert ok.status_code == 200
    clash = _create_course(
        client, admin_headers, "AI", other.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "10:00-12:00"}],
    )
    assert clash.status_code == 400
    assert "room clash" in clash.json()["detail"].lower()


def test_update_course_name_only_does_not_crash(client, admin_headers, faculty):
    """Regression: rename-only updates used to feed tuple slots into the clash
    check (TypeError -> 500)."""
    room = _create_room(client, admin_headers, "CS-501")
    created = _create_course(
        client, admin_headers, "Nets", faculty.id,
        [{"day": "Fri", "room_id": room["id"], "schedule_time": "09:00-10:30"}],
    ).json()
    resp = client.patch(f"/courses/{created['id']}/", json={"name": "Networks"}, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Networks"
    assert resp.json()["schedules"][0]["room_id"] == room["id"]


# ── Availability ─────────────────────────────────────────────────────────────

def test_availability_excludes_booked_room(client, admin_headers, faculty):
    r1 = _create_room(client, admin_headers, "AV-1")
    r2 = _create_room(client, admin_headers, "AV-2")
    _create_course(
        client, admin_headers, "Sys", faculty.id,
        [{"day": "Mon", "room_id": r1["id"], "schedule_time": "09:00-11:00"}],
    )
    # Overlapping slot: only AV-2 free.
    resp = client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Mon", "schedule_time": "10:00-12:00", **SEM})
    names = [r["name"] for r in resp.json()["items"]]
    assert names == ["AV-2"]
    # Adjacent slot: both free.
    resp = client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Mon", "schedule_time": "11:00-12:30", **SEM})
    assert [r["name"] for r in resp.json()["items"]] == ["AV-1", "AV-2"]
    # Other day: both free.
    resp = client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Tue", "schedule_time": "09:00-11:00", **SEM})
    assert [r["name"] for r in resp.json()["items"]] == ["AV-1", "AV-2"]


def test_availability_exclude_course_id_for_edit(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "AV-3")
    course = _create_course(
        client, admin_headers, "Compilers", faculty.id,
        [{"day": "Thu", "room_id": room["id"], "schedule_time": "09:00-11:00"}],
    ).json()
    busy = client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Thu", "schedule_time": "09:00-11:00", **SEM})
    assert [r["name"] for r in busy.json()["items"]] == []
    assert "no room available" in busy.json()["message"].lower()
    editing = client.get("/rooms/available/", headers=admin_headers,
                         params={"day": "Thu", "schedule_time": "09:00-11:00",
                                 "exclude_course_id": course["id"], **SEM})
    assert [r["name"] for r in editing.json()["items"]] == ["AV-3"]


def test_availability_invalid_inputs(client, admin_headers):
    assert client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Funday", "schedule_time": "09:00-10:00", **SEM}).status_code == 400
    assert client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Mon", "schedule_time": "25:00-99:99", **SEM}).status_code == 400


# ── Rename cascade / delete guard / occupancy ───────────────────────────────

def test_room_rename_cascades_to_schedules(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "REN-1")
    course = _create_course(
        client, admin_headers, "Graphics", faculty.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "13:00-14:30"}],
    ).json()
    resp = client.patch(f"/rooms/{room['id']}/", json={"name": "REN-1-NEW"}, headers=admin_headers)
    assert resp.status_code == 200
    fetched = client.get(f"/courses/{course['id']}/", headers=admin_headers).json()
    assert fetched["schedules"][0]["room_number"] == "REN-1-NEW"


def test_delete_room_in_use_409(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "USED-1")
    _create_course(
        client, admin_headers, "OS", faculty.id,
        [{"day": "Tue", "room_id": room["id"], "schedule_time": "09:00-10:30"}],
    )
    resp = client.delete(f"/rooms/{room['id']}/", headers=admin_headers)
    assert resp.status_code == 409


def test_deactivated_room_hidden_from_availability(client, admin_headers):
    room = _create_room(client, admin_headers, "HID-1")
    client.patch(f"/rooms/{room['id']}/", json={"is_active": False}, headers=admin_headers)
    resp = client.get("/rooms/available/", headers=admin_headers,
                      params={"day": "Mon", "schedule_time": "09:00-10:00", **SEM})
    assert [r["name"] for r in resp.json()["items"]] == []


def test_occupancy_grid_and_utilization(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "OCC-1")
    _create_course(
        client, admin_headers, "Stats", faculty.id,
        [
            {"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-11:00"},
            {"day": "Wed", "room_id": room["id"], "schedule_time": "14:00-16:00"},
        ],
    )
    resp = client.get(f"/rooms/{room['id']}/occupancy/", headers=admin_headers, params=SEM)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total_bookings"] == 2
    assert data["utilization_percent"] > 0
    mon = next(d for d in data["days"] if d["day"] == "Mon")
    assert mon["bookings"][0]["course_name"] == "Stats"
    assert mon["bookings"][0]["schedule_time"] == "09:00-11:00"
    # Free windows around the 09:00-11:00 booking within 08:00-21:00.
    assert mon["free_windows"] == ["08:00-09:00", "11:00-21:00"]
    tue = next(d for d in data["days"] if d["day"] == "Tue")
    assert tue["bookings"] == [] and tue["free_windows"] == ["08:00-21:00"]


def test_room_list_shows_bookings_count(client, admin_headers, faculty):
    room = _create_room(client, admin_headers, "CNT-1")
    _create_course(
        client, admin_headers, "Discrete", faculty.id,
        [{"day": "Mon", "room_id": room["id"], "schedule_time": "09:00-10:00"},
         {"day": "Wed", "room_id": room["id"], "schedule_time": "09:00-10:00"}],
    )
    resp = client.get("/rooms/", headers=admin_headers, params=SEM)
    row = next(r for r in resp.json()["items"] if r["name"] == "CNT-1")
    assert row["bookings_count"] == 2
