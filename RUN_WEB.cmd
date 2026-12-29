@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run python -m venv .venv and install backend\requirements.txt first.
  exit /b 2
)
echo API: http://127.0.0.1:5000/api/health
echo Start the frontend separately: .venv\Scripts\python.exe scripts\serve_frontend.py
".venv\Scripts\python.exe" backend\run.py
if errorlevel 1 pause

