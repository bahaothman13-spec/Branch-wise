@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run python -m venv .venv and install backend\requirements.txt first.
  exit /b 2
)
echo Open http://127.0.0.1:5000 after the server starts.
".venv\Scripts\python.exe" backend\run.py
if errorlevel 1 pause

