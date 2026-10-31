@echo off
title Natural Pause Transcriber
cd /d "%~dp0"

if "%~1"=="" (
    echo [ERROR] No audio file selected!
    echo.
    echo Usage: Drag and drop an audio or video file (MP3, WAV, M4A, MP4) onto this .bat file.
    echo.
    pause
    exit /b
)

echo ========================================================
echo   NATURAL PAUSE-BASED VOICEOVER TRANSCRIBER
echo ========================================================
echo Input File: %~1
echo.

python "%~dp0pause_transcribe.py" "%~1" --min-pause 0.22 --punct-pause 0.08

echo.
echo Process finished!
pause
