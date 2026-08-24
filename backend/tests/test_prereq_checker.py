"""
Section D2 — Prerequisite Checker Unit Tests
Tests the _check_prerequisites function (Milestone #7: Pre-requisite Enforcement).

Scenarios:
1. No prerequisite set → always allowed
2. Empty prerequisite string → always allowed
3. Single prereq, student completed it (inactive) → allowed
4. Single prereq, student has NOT completed it → blocked
5. Multiple prereqs, all completed → allowed
6. Multiple prereqs, some missing → blocked with specific missing names
7. Student enrolled in prereq but it's still ACTIVE (not passed) → blocked
8. Prerequisite name matching is case-insensitive
9. Prerequisite name matching trims whitespace
10. Student has completed unrelated courses but not the prereq → blocked
11. self_register_for_course enforces prereqs end-to-end
12. Admin bulk-enroll bypasses prereq check (admin registration uses different path)
"""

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


def _make_course(db, name, instructor_id, is_active=True, prereqs=None,
                 semester="Spring", year=2025):
    from app.models.course import Course
    c = Course(
        name=name,
        instructor_id=instructor_id,
        semester=semester,
        year=year,
        max_seats=30,
        is_active=is_active,
        prerequisite_names=prereqs,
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


def _check(db, user_id, course):
    from app.api.functions.course import _check_prerequisites
    _check_prerequisites(db, user_id, course)


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestPrereqCheckerUnit:

    def test_no_prereq_always_allowed(self, test_db):
        """course.prerequisite_names = None → no check performed."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i1@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s1@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS101", inst.id, prereqs=None)
        _check(test_db, student.id, course)  # must not raise

    def test_empty_prereq_string_always_allowed(self, test_db):
        """prerequisite_names = '' → treated as no prereqs."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i2@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s2@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS102", inst.id, prereqs="")
        _check(test_db, student.id, course)

    def test_whitespace_only_prereq_allowed(self, test_db):
        """prerequisite_names = '   ' → parsed as empty list → allowed."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i3@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s3@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS103", inst.id, prereqs="   ,  ,  ")
        _check(test_db, student.id, course)

    def test_single_prereq_completed_allowed(self, test_db):
        """Student passed an INACTIVE course matching prereq name → allowed."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i4@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s4@t.com", UserRole.STUDENT)

        prereq_course = _make_course(test_db, "CS100", inst.id, is_active=False)
        _enroll(test_db, student.id, prereq_course.id)

        target = _make_course(test_db, "CS200", inst.id, prereqs="CS100")
        _check(test_db, student.id, target)  # must not raise

    def test_single_prereq_not_completed_blocked(self, test_db):
        """Student hasn't taken the prereq at all → 400."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i5@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s5@t.com", UserRole.STUDENT)

        target = _make_course(test_db, "CS201", inst.id, prereqs="CS100")
        with pytest.raises(HTTPException) as exc:
            _check(test_db, student.id, target)
        assert exc.value.status_code == 400
        assert "cs100" in exc.value.detail.lower()

    def test_all_prereqs_completed_allowed(self, test_db):
        """Student completed all 3 prereqs → allowed."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i6@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s6@t.com", UserRole.STUDENT)

        for name in ["CS100", "CS101", "CS102"]:
            c = _make_course(test_db, name, inst.id, is_active=False)
            _enroll(test_db, student.id, c.id)

        target = _make_course(test_db, "CS300", inst.id, prereqs="CS100, CS101, CS102")
        _check(test_db, student.id, target)

    def test_some_prereqs_missing_blocked_with_names(self, test_db):
        """Student completed CS100 but not CS101 → blocked, error names CS101."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i7@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s7@t.com", UserRole.STUDENT)

        c100 = _make_course(test_db, "CS100", inst.id, is_active=False)
        _enroll(test_db, student.id, c100.id)

        target = _make_course(test_db, "CS301", inst.id, prereqs="CS100, CS101")
        with pytest.raises(HTTPException) as exc:
            _check(test_db, student.id, target)
        assert exc.value.status_code == 400
        assert "cs101" in exc.value.detail.lower()
        assert "cs100" not in exc.value.detail.lower()  # CS100 is met

    def test_active_enrollment_does_not_satisfy_prereq(self, test_db):
        """Currently enrolled (active) courses don't count — must be INACTIVE (completed)."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i8@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s8@t.com", UserRole.STUDENT)

        # Prereq course is ACTIVE — student is enrolled but hasn't finished it
        prereq = _make_course(test_db, "CS100", inst.id, is_active=True)
        _enroll(test_db, student.id, prereq.id)

        target = _make_course(test_db, "CS202", inst.id, prereqs="CS100")
        with pytest.raises(HTTPException) as exc:
            _check(test_db, student.id, target)
        assert exc.value.status_code == 400

    def test_prereq_check_is_case_insensitive(self, test_db):
        """Prereq 'cs100' matches completed course named 'CS100'."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i9@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s9@t.com", UserRole.STUDENT)

        c = _make_course(test_db, "CS100", inst.id, is_active=False)
        _enroll(test_db, student.id, c.id)

        # prereq name in lowercase
        target = _make_course(test_db, "CS203", inst.id, prereqs="cs100")
        _check(test_db, student.id, target)  # must not raise

    def test_prereq_check_trims_whitespace(self, test_db):
        """Prerequisite names with extra spaces are still matched correctly."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i10@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s10@t.com", UserRole.STUDENT)

        c = _make_course(test_db, "CS100", inst.id, is_active=False)
        _enroll(test_db, student.id, c.id)

        # Prereq has extra spaces in the name
        target = _make_course(test_db, "CS204", inst.id, prereqs="  CS100  ")
        _check(test_db, student.id, target)

    def test_unrelated_courses_do_not_satisfy_prereq(self, test_db):
        """Student completed CS999 but prereq is CS100 → still blocked."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i11@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s11@t.com", UserRole.STUDENT)

        unrelated = _make_course(test_db, "CS999", inst.id, is_active=False)
        _enroll(test_db, student.id, unrelated.id)

        target = _make_course(test_db, "CS205", inst.id, prereqs="CS100")
        with pytest.raises(HTTPException) as exc:
            _check(test_db, student.id, target)
        assert exc.value.status_code == 400


# ── End-to-end via self_register_for_course ──────────────────────────────────

class TestPrereqEnforcementEndToEnd:

    def test_self_register_blocked_missing_prereq(self, test_db):
        """self_register_for_course raises 400 when prereq not completed."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import self_register_for_course

        inst = _make_user(test_db, "i12@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s12@t.com", UserRole.STUDENT)

        target = _make_course(test_db, "CS300", inst.id,
                              is_active=True, prereqs="CS100")

        with pytest.raises(HTTPException) as exc:
            self_register_for_course(test_db, student.id, target.id)
        assert exc.value.status_code == 400
        assert "prereq" in exc.value.detail.lower() or "cs100" in exc.value.detail.lower()

    def test_self_register_allowed_when_prereq_met(self, test_db):
        """self_register_for_course succeeds when all prereqs completed."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import self_register_for_course

        inst = _make_user(test_db, "i13@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s13@t.com", UserRole.STUDENT)

        prereq = _make_course(test_db, "CS100", inst.id,
                              is_active=False, semester="Fall", year=2024)
        _enroll(test_db, student.id, prereq.id)

        target = _make_course(test_db, "CS301", inst.id,
                              is_active=True, prereqs="CS100")
        reg = self_register_for_course(test_db, student.id, target.id)
        assert reg.user_id == student.id
        assert reg.course_id == target.id

    def test_self_register_no_prereq_always_works(self, test_db):
        """Student with no completed courses can register for a course with no prereqs."""
        from app.utils.constant.globals import UserRole
        from app.api.functions.course import self_register_for_course

        inst = _make_user(test_db, "i14@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s14@t.com", UserRole.STUDENT)

        target = _make_course(test_db, "CS101_free", inst.id, is_active=True)
        reg = self_register_for_course(test_db, student.id, target.id)
        assert reg is not None


# ── API-level prereq enforcement ──────────────────────────────────────────────

class TestPrereqAPIEndpoint:

    def _login(self, client, email):
        res = client.post("/auth/login", data={"username": email, "password": "pass"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_api_blocks_self_register_missing_prereq(self, client, test_db):
        """POST /courses/{id}/self-register/ → 400 when prereq not met."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i15@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s15@t.com", UserRole.STUDENT)
        headers = self._login(client, "s15@t.com")

        target = _make_course(test_db, "CS401", inst.id, is_active=True, prereqs="CS100")

        res = client.post(f"/courses/{target.id}/self-register/", headers=headers)
        assert res.status_code == 400
        assert "prereq" in res.json()["detail"].lower() or "cs100" in res.json()["detail"].lower()

    def test_api_allows_self_register_prereq_met(self, client, test_db):
        """POST /courses/{id}/self-register/ → 200 when prereq is completed."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i16@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s16@t.com", UserRole.STUDENT)
        headers = self._login(client, "s16@t.com")

        prereq = _make_course(test_db, "CS100_a", inst.id, is_active=False,
                              semester="Fall", year=2024)
        _enroll(test_db, student.id, prereq.id)

        target = _make_course(test_db, "CS402", inst.id, is_active=True,
                              prereqs="CS100_a")

        res = client.post(f"/courses/{target.id}/self-register/", headers=headers)
        assert res.status_code == 200

    def test_api_prereq_error_message_includes_missing_course_name(self, client, test_db):
        """Error detail names the specific missing prerequisite."""
        from app.utils.constant.globals import UserRole
        inst = _make_user(test_db, "i17@t.com", UserRole.FACULTY)
        student = _make_user(test_db, "s17@t.com", UserRole.STUDENT)
        headers = self._login(client, "s17@t.com")

        target = _make_course(test_db, "CS403", inst.id, is_active=True,
                              prereqs="Mathematics101")

        res = client.post(f"/courses/{target.id}/self-register/", headers=headers)
        assert res.status_code == 400
        assert "mathematics101" in res.json()["detail"].lower()
