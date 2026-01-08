"""Authentication endpoint tests."""

import pytest


@pytest.mark.unit
def test_login_success(client, test_db):
    """Test successful login."""
    from app.models.user import User
    from passlib.context import CryptContext
    from app.utils.constant.globals import UserRole
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = User(
        email="user@test.com",
        password=pwd_context.hash("password123"),
        role=UserRole.STUDENT
    )
    test_db.add(user)
    test_db.commit()

    response = client.post("/auth/login", data={
        "username": "user@test.com",
        "password": "password123"
    })

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.unit
def test_login_invalid_credentials(client):
    """Test login with invalid credentials."""
    response = client.post("/auth/login", data={
        "username": "wrong@test.com",
        "password": "wrongpass"
    })

    assert response.status_code == 401


@pytest.mark.unit
def test_get_current_user(client, auth_headers):
    """Test getting current user profile."""
    from app.utils.constant.globals import UserRole

    response = client.get("/auth/me", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@test.com"
    assert data["role"] == UserRole.STUDENT.value
