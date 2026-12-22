@echo off
REM PhishGuard Backend v4.7.1 starter — double-click this file.
REM It must sit INSIDE the phishguard-backend-v4.7.1 folder.
REM It does the cd for you, creates the venv if missing,
REM installs requirements, then starts the backend.
cd /d %~dp0
REM --- Nested-folder trap: if you extracted the zip into a folder
REM with the same name, the real files are one level deeper, in
REM phishguard-backend-v4.7.1\phishguard-backend-v4.7.1\ — go in there.
if not exist app.py (
  if exist phishguard-backend-v4.7.1\app.py (
    echo.
    echo Found the files in a folder inside a folder
    echo ^(phishguard-backend-v4.7.1\phishguard-backend-v4.7.1^) —
    echo going into the inner folder...
    cd phishguard-backend-v4.7.1
  ) else (
    echo.
    echo app.py was NOT found here, and not in
    echo phishguard-backend-v4.7.1\phishguard-backend-v4.7.1\ either.
    echo You are in the WRONG folder. This file must sit in the
    echo folder that contains app.py and requirements.txt.
    echo Right now you are in: %CD%
    echo.
    echo See COMPLETE_SETUP.md, "If you see a folder inside a folder".
    pause
    exit /b 1
  )
)
echo ============================================
echo  PhishGuard Backend v4.7.1
echo  Folder: %CD%
echo ============================================
if not exist .venv\Scripts\python.exe (
  echo No virtual environment found — creating one...
  python -m venv .venv
  if errorlevel 1 (
    echo.
    echo Could not create .venv. Make sure Python is installed
    echo and ticked "Add Python to PATH" during install.
    pause
    exit /b 1
  )
)
echo Installing dependencies from requirements.txt...
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Install failed — check the error lines above.
  pause
  exit /b 1
)
echo.
echo Starting backend on http://127.0.0.1:8000 ...
echo Leave this window open. Check http://127.0.0.1:8000/health in Chrome.
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
pause
