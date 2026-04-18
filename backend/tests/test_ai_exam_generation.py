"""AI exam generation endpoint tests."""

from datetime import datetime, timezone

import pytest


@pytest.fixture
def faculty_user(test_db):
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="examfaculty@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY,
        first_name="Exam",
        last_name="Teacher",
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture
def student_user(test_db):
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="examstudent@test.com",
        password=pwd_context.hash("student123"),
        role=UserRole.STUDENT,
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture
def faculty_headers(client, faculty_user):
    response = client.post("/auth/login", data={"username": "examfaculty@test.com", "password": "faculty123"})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_headers(client, student_user):
    response = client.post("/auth/login", data={"username": "examstudent@test.com", "password": "student123"})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def course_and_upload(test_db, faculty_user, tmp_path):
    from app.models.course import Course
    from app.models.course_upload import CourseUpload
    from app.utils.constant.globals import UserRole

    course = Course(name="AI Testing Course", instructor_id=faculty_user.id)
    test_db.add(course)
    test_db.commit()
    test_db.refresh(course)

    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 test")

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=faculty_user.id,
        upload_time=datetime.now(timezone.utc),
        access_role=UserRole.STUDENT,
        name="source.pdf",
        location=str(pdf_path),
        is_course_material=True,
    )
    test_db.add(upload)
    test_db.commit()
    test_db.refresh(upload)
    return course, upload


@pytest.mark.unit
def test_generate_exam_faculty_only(client, student_headers):
    response = client.post(
        "/ai-assistant/generate-exam/",
        headers=student_headers,
        json={
            "course_upload_ids": [1],
            "exam_name": "Mid Term",
            "total_marks": 100,
            "include_mcq": True,
        },
    )
    assert response.status_code == 403


@pytest.mark.unit
def test_generate_exam_requires_section(client, faculty_headers, course_and_upload):
    _, upload = course_and_upload
    response = client.post(
        "/ai-assistant/generate-exam/",
        headers=faculty_headers,
        json={
            "course_upload_ids": [upload.id],
            "exam_name": "Mid Term",
            "total_marks": 100,
            "include_mcq": False,
            "include_scenario_written": False,
            "include_conceptual_written": False,
        },
    )
    assert response.status_code == 400


@pytest.mark.unit
def test_generate_exam_for_other_faculty_course_forbidden(client, test_db, faculty_headers, faculty_user, tmp_path):
    from app.models.user import User
    from app.models.course import Course
    from app.models.course_upload import CourseUpload
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    other_faculty = User(
        email="otherexamfaculty@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY,
        first_name="Other",
        last_name="Teacher",
    )
    test_db.add(other_faculty)
    test_db.commit()
    test_db.refresh(other_faculty)

    other_course = Course(name="Other Course", instructor_id=other_faculty.id)
    test_db.add(other_course)
    test_db.commit()
    test_db.refresh(other_course)

    pdf_path = tmp_path / "other_source.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 other")
    upload = CourseUpload(
        course_id=other_course.id,
        uploader_id=other_faculty.id,
        upload_time=datetime.now(timezone.utc),
        access_role=UserRole.STUDENT,
        name="other_source.pdf",
        location=str(pdf_path),
        is_course_material=True,
    )
    test_db.add(upload)
    test_db.commit()
    test_db.refresh(upload)

    response = client.post(
        "/ai-assistant/generate-exam/",
        headers=faculty_headers,
        json={
            "course_upload_ids": [upload.id],
            "exam_name": "Mid Term",
            "total_marks": 100,
            "include_mcq": True,
        },
    )
    assert response.status_code == 403


@pytest.mark.unit
def test_generate_exam_returns_download_and_no_persistence(client, test_db, faculty_headers, course_and_upload, monkeypatch):
    from app.api.routers import ai_assistant
    from app.models.assignment import Assignment
    from app.models.quiz import Quiz

    _, upload = course_and_upload

    def fake_generate_exam(*args, **kwargs):
        return {
            "raw_text": "===MCQ===\n1. Sample?\nA) A\nB) B\nC) C\nD) D\nCorrect: A\nMarks: 10\n===MARKING_KEY===\nQ1: A",
            "parsed": {
                "mcq_questions": [{
                    "question_number": 1,
                    "question_text": "Sample?",
                    "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                    "correct_answer": "A",
                    "marks": 10.0,
                }],
                "scenario_questions": [],
                "conceptual_questions": [],
                "marking_key_text": "Q1: A",
            },
        }

    def fake_exam_docx(**kwargs):
        with open(kwargs["output_path"], "wb") as file_handle:
            file_handle.write(b"fake exam docx")
        return kwargs["output_path"]

    def fake_key_docx(**kwargs):
        with open(kwargs["output_path"], "wb") as file_handle:
            file_handle.write(b"fake key docx")
        return kwargs["output_path"]

    monkeypatch.setattr(ai_assistant, "_generate_exam_from_pdfs", fake_generate_exam)
    monkeypatch.setattr(ai_assistant, "create_exam_docx", fake_exam_docx)
    monkeypatch.setattr(ai_assistant, "create_exam_marking_key_docx", fake_key_docx)

    before_assignments = test_db.query(Assignment).count()
    before_quizzes = test_db.query(Quiz).count()

    response = client.post(
        "/ai-assistant/generate-exam/",
        headers=faculty_headers,
        json={
            "course_upload_ids": [upload.id],
            "exam_name": "Final Term",
            "total_marks": 100,
            "include_mcq": True,
            "include_scenario_written": False,
            "include_conceptual_written": False,
            "num_mcq_questions": 1,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["file_base64"]
    assert data["file_name"].endswith(".docx")
    assert data["marking_key_file_base64"]
    assert data["exam_name"] == "Final Term"

    after_assignments = test_db.query(Assignment).count()
    after_quizzes = test_db.query(Quiz).count()
    assert after_assignments == before_assignments
    assert after_quizzes == before_quizzes
