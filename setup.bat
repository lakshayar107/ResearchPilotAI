@echo off
REM ==========================================================================
REM  ResearchPilot AI - one-time setup on Windows (run from a fresh clone).
REM  Requires: Python 3.11+ (64-bit; 3.12+ recommended), Node.js 20.19+ or 22.12+,
REM  and an internet connection (packages + embedding model download).
REM  Safe to run again: existing environments are reused.
REM ==========================================================================
setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo === ResearchPilot AI setup ===
echo.

REM ---- 1. Find a suitable Python ---------------------------------------------
set "PY="
for %%P in ("py -3" "python") do (
    if not defined PY (
        %%~P -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) and sys.maxsize > 2**32 else 1)" >nul 2>nul && set "PY=%%~P"
    )
)
if not defined PY (
    echo [ERROR] Python 3.11 or newer, 64-bit, was not found.
    echo         Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    goto :error
)
echo [1/5] Using Python:
%PY% --version

REM ---- 2. Check Node.js / npm ------------------------------------------------
where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js was not found. Install the LTS version from https://nodejs.org/
    goto :error
)
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)"
if errorlevel 1 (
    echo [ERROR] Node.js version is too old. Vite needs Node 20.19+ or 22.12+. Install the current LTS from https://nodejs.org/
    node --version
    goto :error
)
echo [2/5] Using Node.js:
node --version

REM ---- 3. Python virtual environment + backend packages -----------------------
set "VPY=backend\.venv\Scripts\python.exe"
if not exist "%VPY%" (
    echo [3/5] Creating virtual environment in backend\.venv ...
    %PY% -m venv backend\.venv
    if errorlevel 1 goto :error
) else (
    echo [3/5] Reusing existing virtual environment backend\.venv
)
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 goto :error

echo Installing backend packages - exact tested versions, CPU-only PyTorch. This can take several minutes...
"%VPY%" -m pip install -r backend\requirements-lock.txt
if errorlevel 1 (
    echo.
    echo [WARN] The exact tested versions could not be installed on this Python version.
    echo        Falling back to backend\requirements.txt - compatible newer/older versions.
    "%VPY%" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    if errorlevel 1 goto :error
    "%VPY%" -m pip install -r backend\requirements.txt
    if errorlevel 1 goto :error
)

REM ---- 4. Embedding model (cached in data\models for offline use) -------------
echo [4/5] Downloading the embedding model all-MiniLM-L6-v2 - about 90 MB, first time only...
pushd backend
.venv\Scripts\python.exe scripts\download_model.py
if errorlevel 1 (
    popd
    echo [ERROR] Model download failed. Check your internet connection and run setup.bat again.
    goto :error
)
popd

REM ---- 5. Frontend packages --------------------------------------------------
echo [5/5] Installing frontend packages...
pushd frontend
call npm ci
if errorlevel 1 (
    echo [WARN] npm ci failed, trying npm install...
    call npm install
    if errorlevel 1 (
        popd
        goto :error
    )
)
popd

REM ---- Configuration -------------------------------------------------------------
if not exist .env (
    copy .env.example .env >nul
    echo Created .env from .env.example.
)

echo.
echo === Setup complete ===
echo  1. Optional: open .env and set LLM_API_KEY / LLM_BASE_URL / LLM_MODEL.
echo     Without a key the app runs in retrieval-only mode.
echo  2. Terminal 1:  start-backend.bat
echo  3. Terminal 2:  start-frontend.bat   then open http://localhost:5173
exit /b 0

:error
echo.
echo Setup failed. Read the message above, fix the problem and run setup.bat again.
exit /b 1
