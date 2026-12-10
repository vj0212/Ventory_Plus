@echo off
REM Rebuild frontend/dist after a code update, then restart Ventory.
setlocal EnableExtensions
cd /d "%~dp0.."
set "PATH=%PATH%;C:\Program Files\nodejs;%APPDATA%\npm"

where yarn >nul 2>&1
if errorlevel 1 (
    echo Yarn was not found. Run windows\Setup-Ventory.bat first.
    pause
    exit /b 1
)

pushd frontend
call yarn install --frozen-lockfile
if errorlevel 1 (popd & goto :fail)
call yarn build
if errorlevel 1 (popd & goto :fail)
popd
echo.
echo UI rebuilt. Stop and start Ventory to load it.
pause
exit /b 0

:fail
echo UI build failed. Check the message above.
pause
exit /b 1
