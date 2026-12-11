"""Shared test fixtures and configuration."""

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.dependencies import get_db
from app.main import app

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@pytest.fixture(autouse=True)
def _reset_ai_state():
    """Clear in-memory LLM cooldowns and AI throttles between tests."""
    from app.core import llm, throttle
    llm.reset_state()
    throttle.reset()
    yield
    llm.reset_state()
    throttle.reset()


@pytest.fixture
def test_db():
    """Create in-memory SQLite database for testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    # log_audit() opens its own session; keep it on the test database, not the real one.
    import app.core.database as database_module
    original_session_local = database_module.SessionLocal
    database_module.SessionLocal = TestingSessionLocal
    try:
        yield db
    finally:
        database_module.SessionLocal = original_session_local
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(test_db):
    """FastAPI test client with test database."""
    def override_get_db():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client, test_db):
    """Get authentication headers for a test user."""
    from app.models.user import User

    user = User(
        email="test@test.com",
        password=pwd_context.hash("testpass123"),
        role="STUDENT"
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)

    response = client.post("/auth/login", data={
        "username": "test@test.com",
        "password": "testpass123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
