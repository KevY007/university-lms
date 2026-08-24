@echo off
REM Local backend startup (no Docker).
REM Requires: Python 3.12+, uv (pip install uv), backend\.env populated.

cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  echo uv not found. Install: pip install uv
  exit /b 1
)

if not exist .env (
  echo backend\.env not found. Copy .env.example to .env and fill in values.
  exit /b 1
)

echo [backend] uv sync
uv sync --locked || exit /b 1

echo [backend] alembic upgrade head
uv run alembic upgrade head || exit /b 1

if "%PORT%"=="" set PORT=8000
echo [backend] starting uvicorn on http://localhost:%PORT%
uv run uvicorn app.main:app --host 0.0.0.0 --port %PORT% --reload --reload-exclude="chroma_db/*" --reload-exclude="data/*" --reload-exclude=".venv/*"
