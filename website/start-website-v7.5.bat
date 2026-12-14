@echo off
REM PhishGuard Website v7.5 starter — double-click this file.
REM It must sit INSIDE the phishguard-website-v7.5 folder.
REM Serves v7.5 on port 8002 (NOT 8001 — the old v3 server
REM may still be running on 8001, and opening 8001 shows v3).
cd /d %~dp0
if not exist index.html (
  if exist phishguard-website-v7.5\index.html (
    cd phishguard-website-v7.5
  ) else (
    echo.
    echo Could not find index.html here or in a nested
    echo phishguard-website-v7.5 folder. Make sure this file
    echo sits inside the phishguard-website-v7.5 folder.
    pause
    exit /b 1
  )
)
echo ============================================
echo  PhishGuard Website v7.5 — Spatial Depth 3D
echo  Folder: %CD%
echo  Opening http://127.0.0.1:8002/
echo ============================================
echo.
echo Start Backend v4.1 first, then leave this window open.
echo If Chrome shows the old single-page site, you are on
echo port 8001 — use http://127.0.0.1:8002/ instead.
echo.
start "PhishGuard Website v7.5" python -m http.server 8002
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8002/
echo Website v7.5 is running on port 8002.
echo Close the "PhishGuard Website v7.5" window to stop it.
pause
