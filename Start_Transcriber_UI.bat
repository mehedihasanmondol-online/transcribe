@echo off
title Voiceover Pause Transcriber UI
cd /d "%~dp0"
set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
)
"%PYTHON_EXE%" gui_app.py
if errorlevel 1 (
    echo.
    echo An error occurred while running the application.
    pause
)
