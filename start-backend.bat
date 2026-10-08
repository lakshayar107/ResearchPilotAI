@echo off
REM Starts the ResearchPilot AI API on http://127.0.0.1:8000  (API docs: /docs)
REM Keep this window open while using the app. Stop with Ctrl+C.
cd /d "%~dp0"
if not exist backend\.venv\Scripts\python.exe (
    echo [ERROR] backend\.venv not found. Run setup.bat first.
    exit /b 1
)
if not exist .env (
    echo [INFO] No .env file found - using defaults, LLM in fallback mode. Create one with: copy .env.example .env
)
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
