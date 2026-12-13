@echo off
setlocal
cd /d "%~dp0.."
if not exist "backend\.venv\Scripts\python.exe" (
    echo Run windows\Setup-Ventory.bat first.
    pause
    exit /b 1
)
"backend\.venv\Scripts\python.exe" scripts\configure_resend.py
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
