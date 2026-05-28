#!/usr/bin/env bash
# Start backend (FastAPI :8000) + frontend (Next.js :3000) together.
# Requires: backend/.env and frontend/.env populated; uv installed; node + npm installed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

cleanup() {
  echo ""
  echo "[stop] killing child processes"
  jobs -p | xargs -r kill 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[start] backend on :8000"
( cd "$ROOT/backend" && ./start.sh ) &

echo "[start] frontend on :3000"
( cd "$ROOT/frontend" && npm run dev ) &

wait
