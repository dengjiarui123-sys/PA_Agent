@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv. See docs/CODEX_ASHARE_DEVELOPMENT.md
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m scripts.start_codex_ashare
if errorlevel 1 pause
