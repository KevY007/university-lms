#!/usr/bin/env bash
# Local backend startup (no Docker).
# Requires: Python 3.12+, uv (https://docs.astral.sh/uv/), backend/.env populated.
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv not found. Install: pip install uv  (or see https://docs.astral.sh/uv/)" >&2
  exit 1
fi

if [ ! -f .env ]; then
  echo "backend/.env not found. Copy .env.example to .env and fill in values." >&2
  exit 1
fi

echo "[backend] uv sync"
uv sync --locked

echo "[backend] alembic upgrade head"
uv run alembic upgrade head

echo "[backend] starting uvicorn on http://localhost:${PORT:-8000}"
exec uv run uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --reload \
  --reload-exclude="chroma_db/*" --reload-exclude="data/*" --reload-exclude=".venv/*"
