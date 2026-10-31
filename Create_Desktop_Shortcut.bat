@echo off
setlocal
echo Creating Desktop Shortcut...

set SCRIPT_DIR=%~dp0
set TARGET=%SCRIPT_DIR%Start_Transcriber_UI.bat
set SHORTCUT=%USERPROFILE%\Desktop\Natural Pause Transcriber.lnk

powershell "$s=(New-Object -COM WScript.Shell).CreateShortcut('%SHORTCUT%');$s.TargetPath='%TARGET%';$s.WorkingDirectory='%SCRIPT_DIR%';$s.IconLocation='%SystemRoot%\System32\shell32.dll,297';$s.Save()"

if exist "%SHORTCUT%" (
    echo.
    echo [SUCCESS] Desktop shortcut created successfully!
    echo You can now launch the app directly from your Desktop.
) else (
    echo [ERROR] Failed to create shortcut.
)
echo.
pause
