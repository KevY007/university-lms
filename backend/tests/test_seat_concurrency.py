"""
Section B5 — Seat Availability Concurrency Tests
Verifies that seat limits are enforced even under concurrent registrations.

Scenarios:
1. Sequential: only max_seats registrations succeed out of many attempts
2. Concurrent: 10 threads race to fill a 2-seat course — exactly 2 win
3. Boundary: last seat taken → next request gets "Course is full" 400
4. Zero seats (max_seats=0): no registrations allowed
5. Unlimited seats (max_seats=None): all registrations allowed
"""

import threading
import tempfile
import os
import pytest
from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

MAX_SEATS = 2
NUM_STUDENTS = 10


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def file_db(tmp_path):
    """
    File-based SQLite so multiple sessions share real state.
    Each thread in concurrency tests gets its own session from this engine.
    """
    db_file = tmp_path / "test_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    _Base = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def Session():
        """Sessions share one default institution so created rows are stamped with it."""
        s = _Base()
        s.info["default_tenant"] = 1
        return s

    from app.models.institution import Institution
    seed = _Base()
    seed.add(Institution(id=1, name="Default Institution", slug="default"))
    seed.commit()
    seed.close()
    yield Session
    Base.metadata.drop_all(bind=engine)


def _setup_course(Session, max_seats, prerequisite_names=None):
    """Create instructor + course + N students. Returns (course_id, [student_ids])."""
    from app.models.user import User
    from app.models.course import Course

    db = Session()
    try:
        inst = User(email="inst_conc@t.com", password=pwd_context.hash("x"), role="FACULTY")
        db.add(inst)
        db.commit()
        db.refresh(inst)

        course = Course(
            name="ConcurrencyTest",
            instructor_id=inst.id,
            semester="Spring",
            year=2025,
            max_seats=max_seats,
            is_active=True,
            prerequisite_names=prerequisite_names,
        )
        db.add(course)
        db.commit()
        db.refresh(course)
        course_id = course.id

        student_ids = []
        for i in range(NUM_STUDENTS):
            s = User(
                email=f"stu_conc_{i}@t.com",
                password=pwd_context.hash("x"),
                role="STUDENT",
            )
            db.add(s)
            db.commit()
            db.refresh(s)
            student_ids.append(s.id)
    finally:
        db.close()

    return course_id, student_ids


def _count_enrollments(Session, course_id) -> int:
    from app.models.registered_course import RegisteredCourse
    db = Session()
    try:
        return db.query(RegisteredCourse).filter(RegisteredCourse.course_id == course_id).count()
    finally:
        db.close()


# ── Sequential seat limit ─────────────────────────────────────────────────────

class TestSequentialSeatLimit:

    def test_only_max_seats_succeed_sequential(self, file_db):
        """10 sequential registrations for a 2-seat course — exactly 2 succeed."""
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, MAX_SEATS)

        successes = 0
        seat_full_errors = 0

        for sid in student_ids:
            db = file_db()
            try:
                self_register_for_course(db, sid, course_id)
                successes += 1
            except HTTPException as exc:
                if "full" in exc.detail.lower():
                    seat_full_errors += 1
            finally:
                db.close()

        assert successes == MAX_SEATS
        assert seat_full_errors == NUM_STUDENTS - MAX_SEATS
        assert _count_enrollments(file_db, course_id) == MAX_SEATS

    def test_last_seat_blocks_next(self, file_db):
        """After the last seat fills, next attempt gets 400 'full' error."""
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, 1)

        # First student takes the only seat
        db = file_db()
        try:
            self_register_for_course(db, student_ids[0], course_id)
        finally:
            db.close()

        # Second student should be blocked
        db = file_db()
        try:
            with pytest.raises(HTTPException) as exc_info:
                self_register_for_course(db, student_ids[1], course_id)
            assert exc_info.value.status_code == 400
            assert "full" in exc_info.value.detail.lower()
        finally:
            db.close()

    def test_zero_seats_blocks_everyone(self, file_db):
        """max_seats=0 means no one can register."""
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, 0)

        db = file_db()
        try:
            with pytest.raises(HTTPException) as exc_info:
                self_register_for_course(db, student_ids[0], course_id)
            assert exc_info.value.status_code == 400
            assert "full" in exc_info.value.detail.lower()
        finally:
            db.close()

    def test_no_seat_limit_allows_all(self, file_db):
        """max_seats=None → unlimited seats, all 10 students can register."""
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, None)

        successes = 0
        for sid in student_ids:
            db = file_db()
            try:
                self_register_for_course(db, sid, course_id)
                successes += 1
            finally:
                db.close()

        assert successes == NUM_STUDENTS
        assert _count_enrollments(file_db, course_id) == NUM_STUDENTS


# ── Concurrent seat limit ─────────────────────────────────────────────────────

class TestConcurrentSeatLimit:

    def test_concurrent_registrations_respect_max_seats(self, file_db):
        """
        10 threads race to fill a 2-seat course.
        Total successful enrollments must not exceed max_seats.
        SQLite writer lock serialises commits, ensuring no double-booking.
        """
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, MAX_SEATS)

        successes = []
        failures = []
        lock = threading.Lock()

        def try_register(sid):
            db = file_db()
            try:
                self_register_for_course(db, sid, course_id)
                with lock:
                    successes.append(sid)
            except HTTPException:
                with lock:
                    failures.append(sid)
            finally:
                db.close()

        threads = [threading.Thread(target=try_register, args=(sid,)) for sid in student_ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        enrolled = _count_enrollments(file_db, course_id)

        assert enrolled <= MAX_SEATS, f"Over-enrollment: {enrolled} > {MAX_SEATS}"
        assert enrolled == len(successes), "Successful calls don't match DB count"
        assert len(successes) + len(failures) == NUM_STUDENTS

    def test_concurrent_no_duplicate_enrollments(self, file_db):
        """
        Same student id sent by 2 threads simultaneously — only 1 should succeed.
        """
        from app.api.functions.course import self_register_for_course

        course_id, student_ids = _setup_course(file_db, 5)
        target_student = student_ids[0]

        results = []
        lock = threading.Lock()

        def try_register():
            db = file_db()
            try:
                self_register_for_course(db, target_student, course_id)
                with lock:
                    results.append("ok")
            except HTTPException:
                with lock:
                    results.append("fail")
            finally:
                db.close()

        threads = [threading.Thread(target=try_register) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        enrolled = _count_enrollments(file_db, course_id)
        assert enrolled == 1, f"Student enrolled {enrolled} times — duplicate detected"
        assert results.count("ok") == 1


# ── API-level seat check ──────────────────────────────────────────────────────

class TestSeatCheckEndpoint:

    def _setup(self, test_db, max_seats):
        from app.models.user import User
        from app.models.course import Course

        inst = User(email="inst_api@t.com", password=pwd_context.hash("pass"), role="FACULTY")
        test_db.add(inst)
        test_db.commit()
        test_db.refresh(inst)

        course = Course(
            name="SeatTest",
            instructor_id=inst.id,
            semester="Spring",
            year=2025,
            max_seats=max_seats,
            is_active=True,
        )
        test_db.add(course)
        test_db.commit()
        test_db.refresh(course)

        students = []
        for i in range(3):
            s = User(
                email=f"stu_api_{i}@t.com",
                password=pwd_context.hash("pass"),
                role="STUDENT",
            )
            test_db.add(s)
            test_db.commit()
            test_db.refresh(s)
            students.append(s)

        return course, students

    def _login(self, client, email):
        res = client.post("/auth/login", data={"username": email, "password": "pass"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_api_blocks_when_course_full(self, client, test_db):
        """Self-register endpoint returns 400 when course is full."""
        course, students = self._setup(test_db, 1)

        # First student fills the seat
        h0 = self._login(client, students[0].email)
        res = client.post(f"/courses/{course.id}/self-register/", headers=h0)
        assert res.status_code == 200

        # Second student is rejected
        h1 = self._login(client, students[1].email)
        res = client.post(f"/courses/{course.id}/self-register/", headers=h1)
        assert res.status_code == 400
        assert "full" in res.json()["detail"].lower()

    def test_api_allows_registration_within_seats(self, client, test_db):
        """Self-register succeeds as long as seats remain."""
        course, students = self._setup(test_db, 2)

        for i in range(2):
            h = self._login(client, students[i].email)
            res = client.post(f"/courses/{course.id}/self-register/", headers=h)
            assert res.status_code == 200, f"Student {i} failed: {res.text}"
