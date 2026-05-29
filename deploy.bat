@echo off
REM Windows shim — runs deploy.ps1 with execution policy bypass.
REM Double-click this or run from cmd:  share\deploy.bat
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1"
pause
