"""Database model tests."""

import pytest


@pytest.mark.unit
def test_user_creation(test_db):
    """Test user model creation."""
    from app.models.user import User
    from passlib.context import CryptContext
    from app.utils.constant.globals import UserRole
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = User(
        email="model@test.com",
        password=pwd_context.hash("password"),
        role=UserRole.STUDENT
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)

    assert user.id is not None
    assert user.email == "model@test.com"
    assert user.role == UserRole.STUDENT


@pytest.mark.unit
def test_course_creation(test_db):
    """Test course model creation."""
    from app.models.user import User
    from app.models.course import Course
    from passlib.context import CryptContext
    from app.utils.constant.globals import UserRole
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = User(
        email="faculty@test.com",
        password=pwd_context.hash("password"),
        role=UserRole.FACULTY
    )
    test_db.add(user)
    test_db.commit()

    course = Course(
        name="Model Test Course",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()
    test_db.refresh(course)

    assert course.id is not None
    assert course.name == "Model Test Course"
    assert course.instructor_id == user.id


@pytest.mark.unit
def test_course_enrollment(test_db):
    """Test course enrollment relationship."""
    from app.models.user import User
    from app.models.course import Course
    from app.models.registered_course import RegisteredCourse
    from passlib.context import CryptContext
    from app.utils.constant.globals import UserRole
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = User(
        email="student@test.com",
        password=pwd_context.hash("password"),
        role=UserRole.STUDENT
    )
    test_db.add(user)
    test_db.commit()

    course = Course(
        name="Enrollment Test",
        instructor_id=user.id
    )
    test_db.add(course)
    test_db.commit()

    enrollment = RegisteredCourse(
        user_id=user.id,
        course_id=course.id
    )
    test_db.add(enrollment)
    test_db.commit()

    assert enrollment.user_id == user.id
    assert enrollment.course_id == course.id
