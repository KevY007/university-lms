"""Assignment submission endpoint tests."""

import pytest
from datetime import datetime, timedelta, timezone


# ============================================================================
# Assignment Submission Tests
# ============================================================================

@pytest.mark.unit
def test_create_submission_success(client, test_db, auth_headers):
    """Test successful assignment submission by student."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    from app.models.registered_course import RegisteredCourse
    test_db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    response = client.post("/assignments/submissions/", headers=auth_headers, json={
        "assignment_id": assignment.id,
        "upload_id": upload.id
    })

    assert response.status_code == 200
    data = response.json()
    assert data["assignment_id"] == assignment.id
    assert data["student_id"] == user.id
    assert data["upload_id"] == upload.id
    assert data["grade"] is None


@pytest.mark.unit
def test_create_submission_resubmission(client, test_db, auth_headers):
    """Test resubmitting an assignment updates the existing submission."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    from app.models.registered_course import RegisteredCourse
    test_db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
    test_db.commit()

    upload1 = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission1.pdf",
        location="/fake/path/submission1.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload1)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload1.id,
        submission_time=datetime.now(timezone.utc),
        grade=50
    )
    test_db.add(submission)
    test_db.commit()
    submission_id = submission.id

    upload2 = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission2.pdf",
        location="/fake/path/submission2.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload2)
    test_db.commit()

    response = client.post("/assignments/submissions/", headers=auth_headers, json={
        "assignment_id": assignment.id,
        "upload_id": upload2.id
    })

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == submission_id
    assert data["upload_id"] == upload2.id
    assert data["grade"] is None


@pytest.mark.unit
def test_create_submission_after_deadline_locked(client, test_db, auth_headers):
    """Test submission after deadline when locked."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) - timedelta(days=1),
        total_marks=100,
        lock_after_deadline=True
    )
    test_db.add(assignment)
    test_db.commit()

    from app.models.registered_course import RegisteredCourse
    test_db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="late.pdf",
        location="/fake/path/late.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    response = client.post("/assignments/submissions/", headers=auth_headers, json={
        "assignment_id": assignment.id,
        "upload_id": upload.id
    })

    assert response.status_code == 400
    assert "deadline" in response.json()["detail"].lower()


@pytest.mark.unit
def test_create_submission_non_student_forbidden(client, test_db, auth_headers):
    """Test non-students cannot submit assignments."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    response = client.post("/assignments/submissions/", headers=auth_headers, json={
        "assignment_id": assignment.id,
        "upload_id": upload.id
    })

    assert response.status_code == 403
    assert "student" in response.json()["detail"].lower()


@pytest.mark.unit
def test_get_submissions_by_assignment(client, test_db, auth_headers):
    """Test getting all submissions for an assignment (faculty only)."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    student1 = User(
        email="student1@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    student2 = User(
        email="student2@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    test_db.add_all([student1, student2])
    test_db.commit()

    upload1 = CourseUpload(
        course_id=course.id,
        uploader_id=student1.id,
        name="sub1.pdf",
        location="/fake/path/sub1.pdf",
        access_role=UserRole.STUDENT
    )
    upload2 = CourseUpload(
        course_id=course.id,
        uploader_id=student2.id,
        name="sub2.pdf",
        location="/fake/path/sub2.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add_all([upload1, upload2])
    test_db.commit()

    sub1 = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=student1.id,
        upload_id=upload1.id,
        submission_time=datetime.now(timezone.utc)
    )
    sub2 = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=student2.id,
        upload_id=upload2.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add_all([sub1, sub2])
    test_db.commit()

    response = client.get(f"/assignments/submissions/assignment/{assignment.id}/", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


@pytest.mark.unit
def test_get_submissions_student_forbidden(client, test_db, auth_headers):
    """Test students cannot view all submissions for an assignment."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    response = client.get(f"/assignments/submissions/assignment/{assignment.id}/", headers=auth_headers)

    assert response.status_code == 403


@pytest.mark.unit
def test_get_my_submissions(client, test_db, auth_headers):
    """Test getting current user's submissions."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.get("/assignments/submissions/my-submissions/", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["student_id"] == user.id


@pytest.mark.unit
def test_get_submission_by_id(client, test_db, auth_headers):
    """Test getting a specific submission by ID."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.get(f"/assignments/submissions/{submission.id}/", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == submission.id


@pytest.mark.unit
def test_get_submission_student_cannot_view_other(client, test_db, auth_headers):
    """Test student cannot view another student's submission."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    other_student = User(
        email="other@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    test_db.add_all([faculty, other_student])
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=other_student.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=other_student.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.get(f"/assignments/submissions/{submission.id}/", headers=auth_headers)

    assert response.status_code == 403


# ============================================================================
# Grading Tests
# ============================================================================

@pytest.mark.unit
def test_grade_submission_success(client, test_db, auth_headers):
    """Test successfully grading a submission."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    student = User(
        email="student@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    test_db.add(student)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=student.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=student.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.post(
        f"/assignments/submissions/{submission.id}/grade/",
        headers=auth_headers,
        json={"grade": "85.5", "feedback": "Good work!"}
    )

    assert response.status_code == 200
    data = response.json()
    assert float(data["grade"]) == 85.5
    assert data["feedback"] == "Good work!"
    assert data["graded_by_id"] == user.id


@pytest.mark.unit
def test_grade_submission_exceeds_total_marks(client, test_db, auth_headers):
    """Test grading with grade exceeding total marks fails."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    student = User(
        email="student@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    test_db.add(student)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=student.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=student.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.post(
        f"/assignments/submissions/{submission.id}/grade/",
        headers=auth_headers,
        json={"grade": "150.0", "feedback": "Too much!"}
    )

    assert response.status_code == 400
    assert "exceed" in response.json()["detail"].lower()


@pytest.mark.unit
def test_grade_submission_student_forbidden(client, test_db, auth_headers):
    """Test students cannot grade submissions."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.post(
        f"/assignments/submissions/{submission.id}/grade/",
        headers=auth_headers,
        json={"grade": "100.0"}
    )

    assert response.status_code == 403


@pytest.mark.unit
def test_delete_submission_success(client, test_db, auth_headers):
    """Test student can delete their own submission."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    submission_id = submission.id

    response = client.delete(f"/assignments/submissions/{submission_id}/", headers=auth_headers)

    assert response.status_code == 200

    deleted = test_db.query(AssignmentSubmission).filter(AssignmentSubmission.id == submission_id).first()
    assert deleted is None


@pytest.mark.unit
def test_delete_submission_other_student_forbidden(client, test_db, auth_headers):
    """Test student cannot delete another student's submission."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    other_student = User(
        email="other@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.STUDENT
    )
    test_db.add_all([faculty, other_student])
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=other_student.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=other_student.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.delete(f"/assignments/submissions/{submission.id}/", headers=auth_headers)

    assert response.status_code == 403


@pytest.mark.unit
def test_get_student_submission_for_assignment(client, test_db, auth_headers):
    """Test getting a specific student's submission for an assignment."""
    from app.models.course import Course
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.course_upload import CourseUpload
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = test_db.query(User).filter(User.email == "test@test.com").first()

    faculty = User(
        email="faculty@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(faculty)
    test_db.commit()

    course = Course(name="Test Course", instructor_id=faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        course_id=course.id,
        created_by_id=faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    upload = CourseUpload(
        course_id=course.id,
        uploader_id=user.id,
        name="submission.pdf",
        location="/fake/path/submission.pdf",
        access_role=UserRole.STUDENT
    )
    test_db.add(upload)
    test_db.commit()

    submission = AssignmentSubmission(
        assignment_id=assignment.id,
        student_id=user.id,
        upload_id=upload.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    response = client.get(
        f"/assignments/submissions/assignment/{assignment.id}/student/{user.id}/",
        headers=auth_headers
    )

    assert response.status_code == 200
    data = response.json()
    assert data["assignment_id"] == assignment.id
    assert data["student_id"] == user.id
