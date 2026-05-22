"""
Section B6 — Schedule Clash Detection Tests
Tests the check_schedule_clash and check_student_schedule_clash functions.

Scenarios:
1. Same room, same day, overlapping time → REJECT (room clash)
2. Same teacher, same day, overlapping time → REJECT (instructor clash)
3. Different rooms, same time → ACCEPT (no clash)
4. Adjacent slots (one ends 10:00, next starts 10:00) → ACCEPT
5. Different days, same room/time → ACCEPT
6. Student enrolled in two clashing course slots → REJECT at registration
7. Student enrolled in non-clashing courses → ACCEPT
"""

import json
import pytest
from fastapi import HTTPException
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_user(db, email, role):
    from app.models.user import User
    u = User(email=email, password=pwd_context.hash("pass"), role=role)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_course(db, name, instructor_id, room, days, time, semester="Spring", year=2025):
    from app.models.course import Course
    c = Course(
        name=name,
        instructor_id=instructor_id,
        room_number=room,
        schedule_days=json.dumps(days),
        schedule_time=time,
        semester=semester,
        year=year,
        max_seats=30,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _enroll(db, user_id, course_id):
    from app.models.registered_course import RegisteredCourse
    rc = RegisteredCourse(user_id=user_id, course_id=course_id)
    db.add(rc)
    db.commit()
    db.refresh(rc)
    return rc


# ── Unit-level: check_schedule_clash function ─────────────────────────────────

class TestScheduleClashFunction:

    def test_room_clash_same_day_overlapping_time(self, test_db):
        """Same room, same day, overlapping time → room clash error."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst1@t.com", UserRole.FACULTY)

        # Existing course: Mon/Wed 09:00-10:30 in R101
        _make_course(test_db, "CS101", instructor.id, "R101", ["Mon", "Wed"], "09:00-10:30")

        # New course: Mon 09:30-11:00 in R101 — overlaps with CS101
        with pytest.raises(HTTPException) as exc_info:
            check_schedule_clash(
                test_db,
                semester="Spring",
                year=2025,
                schedule_days=json.dumps(["Mon"]),
                schedule_time="09:30-11:00",
                room_number="R101",
                instructor_id=999,  # different instructor
            )
        assert exc_info.value.status_code == 400
        assert "Room clash" in exc_info.value.detail

    def test_instructor_clash_same_day_overlapping_time(self, test_db):
        """Same instructor, same day, overlapping time → instructor clash error."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst2@t.com", UserRole.FACULTY)

        # Existing course: Tue/Thu 11:00-13:00 by instructor
        _make_course(test_db, "CS102", instructor.id, "R201", ["Tue", "Thu"], "11:00-13:00")

        # New course: Tue 12:00-14:00 by same instructor — overlaps
        with pytest.raises(HTTPException) as exc_info:
            check_schedule_clash(
                test_db,
                semester="Spring",
                year=2025,
                schedule_days=json.dumps(["Tue"]),
                schedule_time="12:00-14:00",
                room_number="R999",  # different room
                instructor_id=instructor.id,
            )
        assert exc_info.value.status_code == 400
        assert "Instructor clash" in exc_info.value.detail

    def test_different_rooms_same_time_no_clash(self, test_db):
        """Different rooms, same day and time → no clash."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst3@t.com", UserRole.FACULTY)
        instructor2 = _make_user(test_db, "inst4@t.com", UserRole.FACULTY)

        _make_course(test_db, "CS103", instructor.id, "R101", ["Mon"], "09:00-10:30")

        # Different room, different instructor → no clash
        check_schedule_clash(
            test_db,
            semester="Spring",
            year=2025,
            schedule_days=json.dumps(["Mon"]),
            schedule_time="09:00-10:30",
            room_number="R102",  # different room
            instructor_id=instructor2.id,
        )
        # Should not raise

    def test_adjacent_slots_not_a_clash(self, test_db):
        """One ends at 10:30, next starts at 10:30 — adjacent is NOT a clash."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst5@t.com", UserRole.FACULTY)
        instructor2 = _make_user(test_db, "inst6@t.com", UserRole.FACULTY)

        _make_course(test_db, "CS104", instructor.id, "R101", ["Mon"], "08:30-10:30")

        # Next slot starts exactly when previous ends → adjacent, no overlap
        check_schedule_clash(
            test_db,
            semester="Spring",
            year=2025,
            schedule_days=json.dumps(["Mon"]),
            schedule_time="10:30-12:30",
            room_number="R101",  # same room — but adjacent
            instructor_id=instructor2.id,
        )
        # Should not raise

    def test_different_days_no_clash(self, test_db):
        """Same room and time but different days → no clash."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst7@t.com", UserRole.FACULTY)
        instructor2 = _make_user(test_db, "inst8@t.com", UserRole.FACULTY)

        _make_course(test_db, "CS105", instructor.id, "R101", ["Mon", "Wed"], "09:00-10:30")

        # Same room, same time, but only on Tue/Thu → no shared day
        check_schedule_clash(
            test_db,
            semester="Spring",
            year=2025,
            schedule_days=json.dumps(["Tue", "Thu"]),
            schedule_time="09:00-10:30",
            room_number="R101",
            instructor_id=instructor2.id,
        )
        # Should not raise

    def test_different_semester_no_clash(self, test_db):
        """Same room, same day+time, but different semester → no clash."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst9@t.com", UserRole.FACULTY)
        instructor2 = _make_user(test_db, "inst10@t.com", UserRole.FACULTY)

        _make_course(test_db, "CS106", instructor.id, "R101", ["Mon"], "09:00-10:30",
                     semester="Fall", year=2024)

        # Same room/time but Spring 2025 → different semester
        check_schedule_clash(
            test_db,
            semester="Spring",
            year=2025,
            schedule_days=json.dumps(["Mon"]),
            schedule_time="09:00-10:30",
            room_number="R101",
            instructor_id=instructor2.id,
        )
        # Should not raise

    def test_exclude_self_on_update(self, test_db):
        """Updating a course should not clash with itself."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_schedule_clash
        instructor = _make_user(test_db, "inst11@t.com", UserRole.FACULTY)

        course = _make_course(test_db, "CS107", instructor.id, "R101", ["Mon"], "09:00-10:30")

        # Updating same course — exclude_course_id should prevent self-clash
        check_schedule_clash(
            test_db,
            semester="Spring",
            year=2025,
            schedule_days=json.dumps(["Mon"]),
            schedule_time="09:00-10:30",
            room_number="R101",
            instructor_id=instructor.id,
            exclude_course_id=course.id,
        )
        # Should not raise


# ── Student registration clash ────────────────────────────────────────────────

class TestStudentScheduleClash:

    def test_student_cannot_register_clashing_course(self, test_db):
        """Student already enrolled in Mon 09:00-10:30 course; registering for
        another Mon 09:30-11:00 course in same semester should fail."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_student_schedule_clash
        instructor = _make_user(test_db, "inst12@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "stud1@t.com", UserRole.STUDENT)

        existing = _make_course(test_db, "CS108", instructor.id, "R101", ["Mon", "Wed"], "09:00-10:30")
        new_course = _make_course(test_db, "CS109", instructor.id, "R202", ["Mon"], "09:30-11:00")

        _enroll(test_db, student.id, existing.id)

        with pytest.raises(HTTPException) as exc_info:
            check_student_schedule_clash(test_db, student.id, new_course)
        assert exc_info.value.status_code == 400
        assert "Schedule clash" in exc_info.value.detail

    def test_student_can_register_non_clashing_course(self, test_db):
        """Student enrolled in Mon/Wed 09:00-10:30; can register Tue/Thu 11:00-13:00."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_student_schedule_clash
        instructor = _make_user(test_db, "inst13@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "stud2@t.com", UserRole.STUDENT)

        existing = _make_course(test_db, "CS110", instructor.id, "R101", ["Mon", "Wed"], "09:00-10:30")
        new_course = _make_course(test_db, "CS111", instructor.id, "R202", ["Tue", "Thu"], "11:00-13:00")

        _enroll(test_db, student.id, existing.id)

        check_student_schedule_clash(test_db, student.id, new_course)
        # Should not raise

    def test_student_adjacent_slots_allowed(self, test_db):
        """Mon ends 10:30, new course starts 10:30 → adjacent is OK."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_student_schedule_clash
        instructor = _make_user(test_db, "inst14@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "stud3@t.com", UserRole.STUDENT)

        existing = _make_course(test_db, "CS112", instructor.id, "R101", ["Mon"], "08:30-10:30")
        new_course = _make_course(test_db, "CS113", instructor.id, "R202", ["Mon"], "10:30-12:30")

        _enroll(test_db, student.id, existing.id)

        check_student_schedule_clash(test_db, student.id, new_course)
        # Should not raise (adjacent, not overlapping)

    def test_no_clash_when_course_has_no_schedule(self, test_db):
        """A course with no schedule info should never cause a clash."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import check_student_schedule_clash
        instructor = _make_user(test_db, "inst15@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "stud4@t.com", UserRole.STUDENT)

        existing = _make_course(test_db, "CS114", instructor.id, "R101", ["Mon"], "09:00-10:30")
        # New course has no schedule info
        from app.models.course import Course
        no_sched = Course(name="CS115", instructor_id=instructor.id, semester="Spring", year=2025, max_seats=30)
        test_db.add(no_sched)
        test_db.commit()
        test_db.refresh(no_sched)

        _enroll(test_db, student.id, existing.id)

        # No schedule on new_course → check should pass silently
        check_student_schedule_clash(test_db, student.id, no_sched)


# ── API-level clash check endpoint ────────────────────────────────────────────

class TestClashCheckEndpoint:

    def _login(self, client, email):
        res = client.post("/auth/login", data={"username": email, "password": "pass"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_clash_check_endpoint_detects_room_clash(self, client, test_db):
        """POST /courses/check-clash/ returns 400 on room clash."""
        from app.utils.constant.globals import UserRole
        admin = _make_user(test_db, "adm1@t.com", UserRole.ADMIN)
        instructor = _make_user(test_db, "inst16@t.com", UserRole.FACULTY)
        _make_course(test_db, "CS116", instructor.id, "R101", ["Mon"], "09:00-10:30")
        headers = self._login(client, "adm1@t.com")

        res = client.post("/courses/check-clash/", headers=headers, json={
            "semester": "Spring",
            "year": 2025,
            "schedule_days": json.dumps(["Mon"]),
            "schedule_time": "09:30-11:00",
            "room_number": "R101",
            "instructor_id": 9999,
        })
        assert res.status_code == 400
        assert "clash" in res.json()["detail"].lower()

    def test_clash_check_endpoint_passes_clean_schedule(self, client, test_db):
        """POST /courses/check-clash/ returns 200 when no conflicts."""
        from app.utils.constant.globals import UserRole
        admin = _make_user(test_db, "adm2@t.com", UserRole.ADMIN)
        instructor = _make_user(test_db, "inst17@t.com", UserRole.FACULTY)
        _make_course(test_db, "CS117", instructor.id, "R101", ["Mon"], "09:00-10:30")
        headers = self._login(client, "adm2@t.com")

        res = client.post("/courses/check-clash/", headers=headers, json={
            "semester": "Spring",
            "year": 2025,
            "schedule_days": json.dumps(["Tue"]),
            "schedule_time": "09:00-10:30",
            "room_number": "R101",
            "instructor_id": instructor.id,
        })
        assert res.status_code == 200
        assert res.json()["clash"] is False

    def test_clash_check_forbidden_for_non_admin(self, client, test_db):
        """Non-admin cannot use the clash check endpoint."""
        from app.utils.constant.globals import UserRole
        student = _make_user(test_db, "stud5@t.com", UserRole.STUDENT)
        headers = self._login(client, "stud5@t.com")

        res = client.post("/courses/check-clash/", headers=headers, json={
            "semester": "Spring",
            "year": 2025,
            "schedule_days": json.dumps(["Mon"]),
            "schedule_time": "09:00-10:30",
            "room_number": "R101",
            "instructor_id": 1,
        })
        assert res.status_code == 403
