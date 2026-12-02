@echo off
cd /d "%~dp0"
title JARVIS
where py >nul 2>nul
if %errorlevel%==0 (
  py jarvis.py
) else (
  python jarvis.py
)
echo.
echo JARVIS has stopped. If you saw an error above, make sure Python is installed.
pause
