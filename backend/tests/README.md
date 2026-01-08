# Backend Testing

Professional testing suite for UniWise backend.

## Setup

Install test dependencies:

```bash
cd backend
uv sync --group dev
```

## Running Tests

```bash
# Run all tests
PYTHONPATH=/workspaces/uniwise-base/backend uv run pytest

# Or use the helper script
./run_tests.sh

# Run with verbose output
PYTHONPATH=/workspaces/uniwise-base/backend uv run pytest -v

# Run specific test file
PYTHONPATH=/workspaces/uniwise-base/backend uv run pytest tests/test_auth.py

# Run by marker
PYTHONPATH=/workspaces/uniwise-base/backend uv run pytest -m unit

# Stop on first failure
PYTHONPATH=/workspaces/uniwise-base/backend uv run pytest -x
```

## Test Structure

```
tests/
├── conftest.py           # Shared fixtures
├── test_auth.py          # Authentication tests
├── test_courses.py       # Course management tests
├── test_assignments.py   # Assignment tests
└── test_models.py        # Database model tests
```

## Writing Tests

Tests use pytest with async support. Key fixtures:

- `test_db` - In-memory SQLite database
- `client` - FastAPI test client
- `auth_headers` - Authentication headers

Example:

```python
@pytest.mark.unit
def test_example(client, auth_headers):
    response = client.get("/endpoint", headers=auth_headers)
    assert response.status_code == 200
```

## CI/CD Integration

Add to your CI pipeline:

```yaml
- name: Run tests
  run: |
    cd backend
    uv sync --group dev
    pytest
```
