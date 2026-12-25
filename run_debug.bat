@echo off
title Polish AI (Debug Console)
cd /d "%~dp0"
echo Starting Polish AI in Debug Mode...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)
pause
