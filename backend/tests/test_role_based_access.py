"""
Section B4 — Role-Based Access Tests
Verifies that role guards correctly block unauthorized access.

Tests:
1. Student cannot access admin-only routes (403)
2. Student cannot create/update courses (403)
3. Student cannot create quizzes (403)
4. Teacher cannot self-register for courses (403)
5. Teacher cannot access another teacher's course submissions (403)
6. Admin can access all management routes (200)
7. Unauthenticated requests to protected routes return 401
"""

import pytest
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── Shared helpers ─────────────────────────────────────────────────────────────

def _make_user(db, email: str, role, first_name="Test"):
    from app.models.user import User
    u = User(email=email, password=pwd_context.hash("pass123"), role=role, first_name=first_name)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _login(client, email: str, password: str = "pass123") -> dict:
    res = client.post("/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _make_course(db, instructor_id: int, name="CS101", semester="Spring", year=2025):
    from app.models.course import Course
    c = Course(name=name, instructor_id=instructor_id, semester=semester, year=year, max_seats=30)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


# ── 1. Unauthenticated → 401 ──────────────────────────────────────────────────

@pytest.mark.unit
def test_unauth_get_courses_returns_401(client):
    """No token → 401 on protected route."""
    res = client.get("/courses/")
    assert res.status_code == 401


@pytest.mark.unit
def test_unauth_get_users_returns_401(client):
    res = client.get("/users/")
    assert res.status_code == 401


@pytest.mark.unit
def test_unauth_create_quiz_returns_401(client):
    res = client.post("/quizzes/", json={})
    assert res.status_code == 401


# ── 2. Student blocked from admin-only routes ─────────────────────────────────

@pytest.mark.unit
def test_student_cannot_create_course(client, test_db):
    from app.utils.constant.globals import UserRole
    faculty = _make_user(test_db, "faculty1@test.com", UserRole.FACULTY)
    student = _make_user(test_db, "student1@test.com", UserRole.STUDENT)
    headers = _login(client, "student1@test.com")

    res = client.post("/courses/", headers=headers, json={
        "name": "Blocked Course",
        "instructor_id": faculty.id,
    })
    assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"


@pytest.mark.unit
def test_student_cannot_update_course(client, test_db):
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin1@test.com", UserRole.ADMIN)
    student = _make_user(test_db, "student2@test.com", UserRole.STUDENT)
    course = _make_course(test_db, admin.id)
    headers = _login(client, "student2@test.com")

    res = client.patch(f"/courses/{course.id}/", headers=headers, json={"name": "Hacked"})
    assert res.status_code == 403


@pytest.mark.unit
def test_student_cannot_delete_course(client, test_db):
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin2@test.com", UserRole.ADMIN)
    student = _make_user(test_db, "student3@test.com", UserRole.STUDENT)
    course = _make_course(test_db, admin.id)
    headers = _login(client, "student3@test.com")

    res = client.delete(f"/courses/{course.id}/", headers=headers)
    assert res.status_code == 403


@pytest.mark.unit
def test_student_cannot_get_all_users(client, test_db):
    from app.utils.constant.globals import UserRole
    student = _make_user(test_db, "student4@test.com", UserRole.STUDENT)
    headers = _login(client, "student4@test.com")

    res = client.get("/users/", headers=headers)
    assert res.status_code == 403


@pytest.mark.unit
def test_student_cannot_advance_semester(client, test_db):
    from app.utils.constant.globals import UserRole
    student = _make_user(test_db, "student5@test.com", UserRole.STUDENT)
    headers = _login(client, "student5@test.com")

    res = client.post("/courses/semester/advance/", headers=headers)
    assert res.status_code == 403


# ── 3. Student blocked from quiz/assignment creation ─────────────────────────

@pytest.mark.unit
def test_student_cannot_create_quiz(client, test_db):
    from datetime import datetime, timezone
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin3@test.com", UserRole.ADMIN)
    student = _make_user(test_db, "student6@test.com", UserRole.STUDENT)
    course = _make_course(test_db, admin.id)
    headers = _login(client, "student6@test.com")

    res = client.post("/quizzes/", headers=headers, json={
        "course_id": course.id,
        "title": "Evil Quiz",
        "deadline": datetime.now(timezone.utc).isoformat(),
        "total_marks": 10,
        "questions": [],
    })
    assert res.status_code == 403


# ── 4. Faculty blocked from self-registration ─────────────────────────────────

@pytest.mark.unit
def test_faculty_cannot_self_register(client, test_db):
    from app.utils.constant.globals import UserRole
    faculty = _make_user(test_db, "faculty2@test.com", UserRole.FACULTY)
    course = _make_course(test_db, faculty.id)
    headers = _login(client, "faculty2@test.com")

    res = client.post(f"/courses/{course.id}/self-register/", headers=headers)
    assert res.status_code == 403


# ── 5. Faculty blocked from other faculty's course data ──────────────────────

@pytest.mark.unit
def test_faculty_cannot_view_other_courses_students(client, test_db):
    from app.utils.constant.globals import UserRole
    faculty_a = _make_user(test_db, "fa@test.com", UserRole.FACULTY)
    faculty_b = _make_user(test_db, "fb@test.com", UserRole.FACULTY)
    # Course belongs to faculty_a
    course = _make_course(test_db, faculty_a.id)
    headers_b = _login(client, "fb@test.com")

    res = client.get(f"/courses/{course.id}/students/", headers=headers_b)
    assert res.status_code == 403


# ── 6. Admin can access management routes ────────────────────────────────────

@pytest.mark.unit
def test_admin_can_create_course(client, test_db):
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin4@test.com", UserRole.ADMIN)
    headers = _login(client, "admin4@test.com")

    res = client.post("/courses/", headers=headers, json={
        "name": "Admin Course",
        "instructor_id": admin.id,
    })
    assert res.status_code == 200


@pytest.mark.unit
def test_admin_can_list_users(client, test_db):
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin5@test.com", UserRole.ADMIN)
    headers = _login(client, "admin5@test.com")

    res = client.get("/users/", headers=headers)
    assert res.status_code == 200


@pytest.mark.unit
def test_admin_can_advance_semester(client, test_db):
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin6@test.com", UserRole.ADMIN)
    headers = _login(client, "admin6@test.com")

    res = client.post("/courses/semester/advance/", headers=headers)
    assert res.status_code == 200


# ── 7. Student cannot view other students' submissions ───────────────────────

@pytest.mark.unit
def test_student_cannot_view_all_quiz_submissions(client, test_db):
    from datetime import datetime, timezone
    from app.utils.constant.globals import UserRole
    admin = _make_user(test_db, "admin7@test.com", UserRole.ADMIN)
    student = _make_user(test_db, "student7@test.com", UserRole.STUDENT)
    course = _make_course(test_db, admin.id)

    # Create a quiz directly in DB
    from app.models.quiz import Quiz
    quiz = Quiz(
        course_id=course.id,
        created_by_id=admin.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc),
        total_marks=10,
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    headers = _login(client, "student7@test.com")
    res = client.get(f"/quizzes/submissions/quiz/{quiz.id}/", headers=headers)
    assert res.status_code == 403
