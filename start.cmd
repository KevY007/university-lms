@echo off
REM Start backend (FastAPI :8000) + frontend (Next.js :3000) in separate windows.
REM Requires: backend\.env and frontend\.env populated; uv installed; node + npm installed.

set ROOT=%~dp0

start "uniwise-backend" cmd /k "cd /d %ROOT%backend && start.cmd"
start "uniwise-frontend" cmd /k "cd /d %ROOT%frontend && npm run dev"

echo Both services launching in new windows.
echo Backend:  http://localhost:8000  (Swagger at /docs)
echo Frontend: http://localhost:3000
