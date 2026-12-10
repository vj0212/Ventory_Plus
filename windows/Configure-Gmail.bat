@echo off
REM Configure real Gmail delivery for manager alerts. Double-click this file.
setlocal EnableExtensions
cd /d "%~dp0.."

if not exist "backend\.env" copy "backend\.env.example" "backend\.env" >nul

echo ============================================
echo  Ventory - Gmail alert configuration
echo ============================================
echo.
echo You need a Google App Password, not your normal Gmail password:
echo   1. Enable 2-Step Verification on the Google account.
echo   2. Google Account -^> Security -^> App passwords.
echo   3. Create one named "Ventory" and paste the 16-character value below.
echo.
:ask_gmail
set "GMAIL="
set /p GMAIL=Gmail address (must contain @) [jhavikram533@gmail.com]:
if "%GMAIL%"=="" set "GMAIL=jhavikram533@gmail.com"
echo %GMAIL% | findstr /c:"@" >nul
if errorlevel 1 (
    echo.
    echo That does not look like an email address. Enter the full Gmail address, e.g. name@gmail.com.
    echo.
    goto :ask_gmail
)

:ask_pass
set "APPPASS="
set /p APPPASS=Google App Password (16 letters; spaces are removed):
set "APPPASS=%APPPASS: =%"
if "%APPPASS%"=="" goto :cancel
echo %APPPASS% | findstr /c:"@" >nul
if not errorlevel 1 (
    echo.
    echo That looks like an email address, not an App Password. Paste the 16-character App Password.
    echo.
    goto :ask_pass
)

REM Remove previous active delivery lines, keep the rest/comments.
findstr /v /b /i /c:"MANAGER_EMAIL=" /c:"EMAIL_MODE=" /c:"SMTP_HOST=" /c:"SMTP_PORT=" /c:"SMTP_USER=" /c:"SMTP_PASSWORD=" /c:"SMTP_FROM=" /c:"SMTP_USE_TLS=" /c:"APP_PUBLIC_URL=" "backend\.env" > "backend\.env.tmp"
>> "backend\.env.tmp" echo MANAGER_EMAIL=%GMAIL%
>> "backend\.env.tmp" echo EMAIL_MODE=smtp
>> "backend\.env.tmp" echo SMTP_HOST=smtp.gmail.com
>> "backend\.env.tmp" echo SMTP_PORT=587
>> "backend\.env.tmp" echo SMTP_USER=%GMAIL%
>> "backend\.env.tmp" echo SMTP_PASSWORD=%APPPASS%
>> "backend\.env.tmp" echo SMTP_FROM=%GMAIL%
>> "backend\.env.tmp" echo SMTP_USE_TLS=true
>> "backend\.env.tmp" echo APP_PUBLIC_URL=http://127.0.0.1:8001
move /y "backend\.env.tmp" "backend\.env" >nul

echo.
echo Configured SMTP delivery for %GMAIL%.
echo.
echo 1. Stop Ventory:  windows\Stop-Ventory.bat
echo 2. Start Ventory: windows\Start-Ventory.bat
echo 3. In the UI, Manager Alerts -^> "Test email".
echo If it does not arrive, check the Spam folder and the Ventory Backend window.
echo.
pause
exit /b 0

:cancel
echo Cancelled.
pause
exit /b 1
