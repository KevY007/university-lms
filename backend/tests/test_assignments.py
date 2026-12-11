"""Assignment endpoint tests."""

import pytest
from datetime import datetime, timedelta, timezone


# ============================================================================
# Assignment Creation Tests
# ============================================================================

@pytest.mark.unit
def test_create_assignment_success(client, test_db, auth_headers):
    """Test successful assignment creation by faculty."""
    from app.models.course import Course
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(
        name="Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/assignments/", headers=auth_headers, data={
        "course_id": course.id,
        "title": "Test Assignment",
        "description": "Test Description",
        "deadline": deadline,
        "total_marks": "100.00",
        "lock_after_deadline": True,
        "requires_typed_plagiarism": False
    })

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Assignment"
    assert data["description"] == "Test Description"
    assert data["course_id"] == course.id
    assert data["created_by_id"] == user.id
    assert float(data["total_marks"]) == 100.00
    assert data["lock_after_deadline"] is True
    assert data["requires_typed_plagiarism"] is False


@pytest.mark.unit
def test_create_assignment_with_plagiarism_check(client, test_db, auth_headers):
    """Test creating assignment with the typed plagiarism check enabled."""
    from app.models.course import Course
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/assignments/", headers=auth_headers, data={
        "course_id": course.id,
        "title": "Essay Assignment",
        "description": "Submit a typed essay",
        "deadline": deadline,
        "total_marks": "50.00",
        "requires_typed_plagiarism": True
    })

    assert response.status_code == 200
    data = response.json()
    assert data["requires_typed_plagiarism"] is True


@pytest.mark.unit
def test_create_assignment_faculty_other_course_forbidden(client, test_db, auth_headers):
    """Test faculty cannot create assignment for another instructor's course."""
    from app.models.course import Course
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    # Create another faculty member
    other_faculty = User(
        email="other@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(other_faculty)
    test_db.commit()

    # Course belongs to other faculty
    course = Course(
        name="Other's Course",
        instructor_id=other_faculty.id
    )
    test_db.add(course)
    test_db.commit()

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/assignments/", headers=auth_headers, data={
        "course_id": course.id,
        "title": "Test Assignment",
        "deadline": deadline,
        "total_marks": "100.00"
    })

    assert response.status_code == 403
    assert "your own courses" in response.json()["detail"].lower()


@pytest.mark.unit
def test_create_assignment_student_forbidden(client, test_db, auth_headers):
    """Test students cannot create assignments."""
    from app.models.course import Course
    from app.models.user import User

    user = test_db.query(User).filter(User.email == "test@test.com").first()

    course = Course(
        name="Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/assignments/", headers=auth_headers, data={
        "course_id": course.id,
        "title": "Test Assignment",
        "deadline": deadline,
        "total_marks": "100.00"
    })

    assert response.status_code == 403
    assert "faculty" in response.json()["detail"].lower()


@pytest.mark.unit
def test_create_assignment_invalid_course(client, test_db, auth_headers):
    """Test creating assignment for non-existent course."""
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/assignments/", headers=auth_headers, data={
        "course_id": 999,
        "title": "Test Assignment",
        "deadline": deadline,
        "total_marks": "100.00"
    })

    assert response.status_code == 404


# ============================================================================
# Assignment Retrieval Tests
# ============================================================================

@pytest.mark.unit
def test_get_assignments_by_course(client, test_db, auth_headers):
    """Test getting all assignments for a course."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    course = Course(
        name="Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    deadline1 = datetime.now(timezone.utc) + timedelta(days=7)
    deadline2 = datetime.now(timezone.utc) + timedelta(days=14)

    assignment1 = Assignment(
        title="Assignment 1",
        description="First assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=deadline1,
        total_marks=100
    )
    assignment2 = Assignment(
        title="Assignment 2",
        description="Second assignment",
        course_id=course.id,
        created_by_id=user.id,
        deadline=deadline2,
        total_marks=50
    )
    test_db.add_all([assignment1, assignment2])
    test_db.commit()

    from app.models.registered_course import RegisteredCourse
    test_db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
    test_db.commit()

    response = client.get(f"/assignments/course/{course.id}", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["title"] in ["Assignment 1", "Assignment 2"]


@pytest.mark.unit
def test_get_assignment_by_id(client, test_db, auth_headers):
    """Test getting a specific assignment by ID."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Test Assignment",
        description="Test Description",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    from app.models.registered_course import RegisteredCourse
    test_db.add(RegisteredCourse(user_id=user.id, course_id=course.id))
    test_db.commit()

    response = client.get(f"/assignments/{assignment.id}/", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == assignment.id
    assert data["title"] == "Test Assignment"
    assert "submission_count" in data
    assert "graded_count" in data


@pytest.mark.unit
def test_get_assignment_not_found(client, test_db, auth_headers):
    """Test getting non-existent assignment."""
    response = client.get("/assignments/999/", headers=auth_headers)
    assert response.status_code == 404


# ============================================================================
# Assignment Update Tests
# ============================================================================

@pytest.mark.unit
def test_update_assignment_success(client, test_db, auth_headers):
    """Test updating assignment by owner faculty."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Original Title",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    new_deadline = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()

    response = client.patch(f"/assignments/{assignment.id}/", headers=auth_headers, data={
        "title": "Updated Title",
        "total_marks": "150.00",
        "deadline": new_deadline
    })

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Updated Title"
    assert float(data["total_marks"]) == 150.00


@pytest.mark.unit
def test_update_assignment_partial(client, test_db, auth_headers):
    """Test partial update of assignment."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Original Title",
        description="Original Description",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    response = client.patch(f"/assignments/{assignment.id}/", headers=auth_headers, data={
        "title": "New Title"
    })

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "New Title"
    assert data["description"] == "Original Description"
    assert float(data["total_marks"]) == 100.00


@pytest.mark.unit
def test_update_assignment_forbidden_other_faculty(client, test_db, auth_headers):
    """Test faculty cannot update another faculty's assignment."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    other_faculty = User(
        email="other@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(other_faculty)
    test_db.commit()

    course = Course(name="Other's Course", instructor_id=other_faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Original",
        course_id=course.id,
        created_by_id=other_faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    response = client.patch(f"/assignments/{assignment.id}/", headers=auth_headers, data={
        "title": "Hacked Title"
    })

    assert response.status_code == 403


# ============================================================================
# Assignment Deletion Tests
# ============================================================================

@pytest.mark.unit
def test_delete_assignment_success(client, test_db, auth_headers):
    """Test deleting assignment by owner faculty."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    course = Course(name="Test Course", instructor_id=user.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="To Delete",
        course_id=course.id,
        created_by_id=user.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()
    assignment_id = assignment.id

    response = client.delete(f"/assignments/{assignment_id}/", headers=auth_headers)

    assert response.status_code == 200

    # Verify deletion
    from app.models.assignment import Assignment
    deleted = test_db.query(Assignment).filter(Assignment.id == assignment_id).first()
    assert deleted is None


@pytest.mark.unit
def test_delete_assignment_forbidden_other_faculty(client, test_db, auth_headers):
    """Test faculty cannot delete another faculty's assignment."""
    from app.models.course import Course
    from app.models.assignment import Assignment
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.FACULTY
    test_db.commit()

    other_faculty = User(
        email="other@test.com",
        password=pwd_context.hash("testpass123"),
        role=UserRole.FACULTY
    )
    test_db.add(other_faculty)
    test_db.commit()

    course = Course(name="Other's Course", instructor_id=other_faculty.id)
    test_db.add(course)
    test_db.commit()

    assignment = Assignment(
        title="Original",
        course_id=course.id,
        created_by_id=other_faculty.id,
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=100
    )
    test_db.add(assignment)
    test_db.commit()

    response = client.delete(f"/assignments/{assignment.id}/", headers=auth_headers)

    assert response.status_code == 403
