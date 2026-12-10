@echo off
REM Install/update Python dependencies after pulling a code update. Double-click this file.
setlocal EnableExtensions
cd /d "%~dp0.."

if not exist "backend\.venv\Scripts\python.exe" (
    echo Backend venv missing. Run windows\Setup-Ventory.bat first.
    pause
    exit /b 1
)

echo Updating backend dependencies (includes jsonschema + reportlab)...
"backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements-dev.txt"
if errorlevel 1 (
    echo Dependency update failed. Check the message above.
    pause
    exit /b 1
)

echo.
echo Dependencies updated. Stop and start Ventory.
pause
exit /b 0
