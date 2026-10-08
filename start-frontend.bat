@echo off
REM Starts the ResearchPilot AI web app on http://localhost:5173
REM Keep this window open while using the app. Stop with Ctrl+C.
cd /d "%~dp0frontend"
if not exist node_modules (
    echo [ERROR] frontend\node_modules not found. Run setup.bat first.
    exit /b 1
)
call npm run dev
