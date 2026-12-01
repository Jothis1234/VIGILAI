@echo off
title VIGIL//AI - Desktop Application
color 0B
cd /d "%~dp0"

echo =====================================================================
echo   VIGIL//AI - NATIVE DESKTOP APPLICATION LAUNCHER
echo =====================================================================
echo.
echo Launching native desktop application window...
echo.

if exist "SleepAI.exe" (
    start "" "SleepAI.exe"
) else (
    python desktop_app.py
)
exit
