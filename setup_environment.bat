@echo off
setlocal enabledelayedexpansion
title Natural Pause Transcriber - Auto Setup
cd /d "%~dp0"

echo ========================================================
echo    Natural Pause Transcriber - Environment Setup
echo ========================================================
echo.

:: 1. Check Python Installation
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not found in your system PATH!
    echo Please install Python 3.10+ from https://www.python.org/
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

echo [1/3] Python detected:
python --version
echo.

:: 2. Upgrade pip
echo [2/3] Checking pip...
python -m pip install --upgrade pip --quiet
echo.

:: 3. Install requirements
echo [3/3] Installing dependencies from requirements.txt...
pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to install dependencies. Please check your internet connection.
    pause
    exit /b 1
)

echo.
echo ========================================================
echo [SUCCESS] Setup completed successfully!
echo.
echo You can now run the app via:
echo 1. Start_Transcriber_UI.bat (GUI)
echo 2. Start_Transcriber_UI_Silent.vbs (Silent GUI)
echo 3. Create_Desktop_Shortcut.bat (Desktop Shortcut)
echo ========================================================
echo.
pause
