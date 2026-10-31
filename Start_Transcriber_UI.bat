@echo off
title Voiceover Pause Transcriber UI
cd /d "%~dp0"
python gui_app.py
if errorlevel 1 (
    echo.
    echo An error occurred while running the application.
    pause
)
