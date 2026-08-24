"""
Section D2 — Teacher Upload System Integration Tests (Milestone #2)
Tests POST/GET/DELETE on /uploads/ routes.

Scenarios:
1. Faculty can upload a course material PDF to their own course
2. Faculty cannot upload to another faculty's course (403)
3. Student cannot upload a course material (403)
4. Admin can upload materials to any course
5. Student can upload non-material files if enrolled (assignment submissions)
6. Invalid access_role returns 400
7. Faculty can list uploads for their course
8. Students see only uploads accessible to Student role
9. Delete own upload (faculty)
10. Faculty cannot delete another faculty's upload (403)
"""

import io
import pytest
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


def _make_course(db, name, instructor_id, is_active=True):
    from app.models.course import Course
    c = Course(name=name, instructor_id=instructor_id,
               semester="Spring", year=2025, max_seats=30, is_active=is_active)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _enroll(db, user_id, course_id):
    from app.models.registered_course import RegisteredCourse
    rc = RegisteredCourse(user_id=user_id, course_id=course_id)
    db.add(rc)
    db.commit()


def _login(client, email):
    res = client.post("/auth/login", data={"username": email, "password": "pass"})
    assert res.status_code == 200, f"Login failed: {res.text}"
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _fake_pdf(name="lecture.pdf"):
    """Minimal in-memory file to satisfy the multipart upload."""
    content = b"%PDF-1.4 1 0 obj<</Type/Catalog>>endobj"
    return ("file", (name, io.BytesIO(content), "application/pdf"))


def _fake_txt(name="notes.txt"):
    content = b"Some course notes here."
    return ("file", (name, io.BytesIO(content), "text/plain"))


# ── Upload creation ───────────────────────────────────────────────────────────

class TestUploadCreation:

    def test_faculty_can_upload_material_own_course(self, client, test_db):
        """Instructor uploads a PDF course material to their own course → 200."""
        from app.utils.constant.globals import UserRole
        faculty = _make_user(test_db, "fac1@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS101", faculty.id)
        h = _login(client, "fac1@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["course_id"] == course.id
        assert data["is_course_material"] is True

    def test_faculty_cannot_upload_to_other_course(self, client, test_db):
        """Faculty B cannot upload a material to Faculty A's course → 403."""
        from app.utils.constant.globals import UserRole
        fac_a = _make_user(test_db, "fac_a@t.com", UserRole.FACULTY)
        fac_b = _make_user(test_db, "fac_b@t.com", UserRole.FACULTY)
        course_a = _make_course(test_db, "CS200", fac_a.id)
        h_b = _login(client, "fac_b@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h_b,
            data={"course_id": course_a.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 403

    def test_student_cannot_upload_course_material(self, client, test_db):
        """Student cannot upload `is_course_material=true` files → 403."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac2@t.com", UserRole.FACULTY)
        stu = _make_user(test_db, "stu1@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS102", fac.id)
        _enroll(test_db, stu.id, course.id)
        h = _login(client, "stu1@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 403

    def test_admin_can_upload_material_any_course(self, client, test_db):
        """Admin can upload materials to any course → 200."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac3@t.com", UserRole.FACULTY)
        admin = _make_user(test_db, "adm1@t.com", UserRole.ADMIN)
        course = _make_course(test_db, "CS103", fac.id)
        h = _login(client, "adm1@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 200

    def test_student_can_upload_non_material_if_enrolled(self, client, test_db):
        """Enrolled student can upload a non-material file (e.g. assignment submission)."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac4@t.com", UserRole.FACULTY)
        stu = _make_user(test_db, "stu2@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS104", fac.id)
        _enroll(test_db, stu.id, course.id)
        h = _login(client, "stu2@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "false", "access_role": "Student"},
            files=[_fake_txt()],
        )
        assert res.status_code == 200

    def test_student_upload_blocked_if_not_enrolled(self, client, test_db):
        """Non-enrolled student cannot upload non-material files → 403."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac5@t.com", UserRole.FACULTY)
        stu = _make_user(test_db, "stu3@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS105", fac.id)
        # NOT enrolled
        h = _login(client, "stu3@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "false", "access_role": "Student"},
            files=[_fake_txt()],
        )
        assert res.status_code == 403

    def test_invalid_access_role_returns_400(self, client, test_db):
        """Invalid access_role value returns 400."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac6@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS106", fac.id)
        h = _login(client, "fac6@t.com")

        res = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true",
                  "access_role": "InvalidRole"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 400

    def test_unauthenticated_upload_returns_401(self, client, test_db):
        """No token → 401."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac7@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS107", fac.id)

        res = client.post(
            "/course-uploads/",
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf()],
        )
        assert res.status_code == 401


# ── Upload listing ────────────────────────────────────────────────────────────

class TestUploadListing:

    def test_faculty_can_list_own_course_uploads(self, client, test_db):
        """GET /uploads/course/{id}/ returns uploads for faculty's course."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac8@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS108", fac.id)
        h = _login(client, "fac8@t.com")

        # Upload one file first
        client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf("slide1.pdf")],
        )

        res = client.get(f"/course-uploads/course/{course.id}/", headers=h)
        assert res.status_code == 200
        assert isinstance(res.json(), list)
        assert len(res.json()) >= 1

    def test_enrolled_student_can_list_course_uploads(self, client, test_db):
        """Enrolled student can GET /uploads/course/{id}/materials/."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac9@t.com", UserRole.FACULTY)
        stu = _make_user(test_db, "stu4@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS109", fac.id)
        _enroll(test_db, stu.id, course.id)

        fac_h = _login(client, "fac9@t.com")
        stu_h = _login(client, "stu4@t.com")

        # Faculty uploads a material
        client.post(
            "/course-uploads/",
            headers=fac_h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf("lecture.pdf")],
        )

        res = client.get(f"/course-uploads/course/{course.id}/materials/", headers=stu_h)
        assert res.status_code == 200

    def test_unauthenticated_list_returns_401(self, client, test_db):
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac10@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS110", fac.id)

        res = client.get(f"/course-uploads/course/{course.id}/")
        assert res.status_code == 401


# ── Upload deletion ───────────────────────────────────────────────────────────

class TestUploadDeletion:

    def test_faculty_can_delete_own_upload(self, client, test_db):
        """Instructor can DELETE their own upload."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac11@t.com", UserRole.FACULTY)
        course = _make_course(test_db, "CS111", fac.id)
        h = _login(client, "fac11@t.com")

        up = client.post(
            "/course-uploads/",
            headers=h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf("del_me.pdf")],
        )
        upload_id = up.json()["id"]

        res = client.delete(f"/course-uploads/{upload_id}/", headers=h)
        assert res.status_code == 200

    def test_student_cannot_delete_faculty_upload(self, client, test_db):
        """Student cannot DELETE a course material upload → 403."""
        from app.utils.constant.globals import UserRole
        fac = _make_user(test_db, "fac12@t.com", UserRole.FACULTY)
        stu = _make_user(test_db, "stu5@t.com", UserRole.STUDENT)
        course = _make_course(test_db, "CS112", fac.id)
        _enroll(test_db, stu.id, course.id)

        fac_h = _login(client, "fac12@t.com")
        stu_h = _login(client, "stu5@t.com")

        up = client.post(
            "/course-uploads/",
            headers=fac_h,
            data={"course_id": course.id, "is_course_material": "true", "access_role": "Student"},
            files=[_fake_pdf("protected.pdf")],
        )
        upload_id = up.json()["id"]

        res = client.delete(f"/course-uploads/{upload_id}/", headers=stu_h)
        assert res.status_code == 403
