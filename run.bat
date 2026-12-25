@echo off
title Polish AI Launcher
cd /d "%~dp0"

echo Starting Polish AI...
rem Polish AI has its own Python in the .venv folder, so it does not depend on other apps.
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
) else (
    start "" pythonw main.py
)
exit
