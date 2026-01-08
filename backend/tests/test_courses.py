"""Course endpoint tests."""

import pytest


@pytest.mark.unit
def test_create_course(client, test_db, auth_headers):
    """Test course creation."""
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    # Make user an admin (only admins can create courses)
    user = test_db.query(User).filter(User.email == "test@test.com").first()
    user.role = UserRole.ADMIN
    test_db.commit()

    response = client.post("/courses/", headers=auth_headers, json={
        "name": "Test Course",
        "instructor_id": user.id
    })

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Test Course"
    assert data["instructor_id"] == user.id


@pytest.mark.unit
def test_get_courses(client, test_db, auth_headers):
    """Test getting course list."""
    from app.models.course import Course
    from app.models.user import User

    user = test_db.query(User).filter(User.email == "test@test.com").first()
    course = Course(
        name="Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    response = client.get("/courses/", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) > 0


@pytest.mark.unit
def test_enroll_course(client, test_db, auth_headers):
    """Test course enrollment."""
    from app.models.course import Course
    from app.models.user import User
    from app.utils.constant.globals import UserRole

    user = test_db.query(User).filter(User.email == "test@test.com").first()

    # Make user an admin to enroll
    user.role = UserRole.ADMIN
    test_db.commit()

    course = Course(
        name="Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    response = client.post(f"/courses/{course.id}/enroll/{user.id}/", headers=auth_headers)

    assert response.status_code in [200, 201]
