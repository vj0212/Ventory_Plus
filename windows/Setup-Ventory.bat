@echo off
REM One-time Windows setup. Double-click this file. Approve any UAC/winget prompts.
setlocal EnableExtensions
cd /d "%~dp0.."
set "ROOT=%CD%"

echo ============================================
echo  Ventory Yield Engine - Windows setup
echo  Project: "%ROOT%"
echo ============================================
echo.

if /i "%~1"=="--use-installed" goto :runtimes
where winget >nul 2>&1
if errorlevel 1 (
    echo winget was not found. Install Python 3.11, Node.js 24, MongoDB Community Server
    echo and the Visual C++ 2015-2022 Redistributable manually, then rerun this file.
    goto :runtimes
)

echo Installing Python 3.11, Node.js, MongoDB and the VC++ runtime...
winget install --id Python.Python.3.11 -e --silent --accept-package-agreements --accept-source-agreements
winget install --id OpenJS.NodeJS.LTS -e --silent --accept-package-agreements --accept-source-agreements
winget install --id MongoDB.Server -e --silent --accept-package-agreements --accept-source-agreements
winget install --id Microsoft.VCRedist.2015+.x64 -e --silent --accept-package-agreements --accept-source-agreements

:runtimes
set "PATH=%PATH%;C:\Program Files\nodejs;%APPDATA%\npm"
set "PYTHON="
py -3.11 -c "import sys" >nul 2>&1 && set "PYTHON=py -3.11"
if not defined PYTHON (
    python -c "import sys; sys.exit(sys.version_info[:2] != (3,11))" >nul 2>&1 && set "PYTHON=python"
)
if not defined PYTHON (
    echo Python was not found. Install Python 3.11 and rerun.
    goto :fail
)

echo.
echo Creating the backend virtual environment...

%PYTHON% -m venv "backend\.venv"
if errorlevel 1 goto :fail
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip
"backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
if errorlevel 1 goto :fail
if not exist "backend\.env" copy "backend\.env.example" "backend\.env" >nul

echo.
echo Installing frontend dependencies and building the UI...
where npm >nul 2>&1
if errorlevel 1 (
    echo npm was not found. Reopen this setup after Node.js installation.
    goto :fail
)
call npm install --global yarn@1.22.22
if errorlevel 1 goto :fail
pushd frontend
call yarn install --frozen-lockfile
if errorlevel 1 (popd & goto :fail)
call yarn build
if errorlevel 1 (popd & goto :fail)
popd

echo.
echo Locating MongoDB...
set "MONGOD="
for /f "delims=" %%G in ('where mongod 2^>nul') do set "MONGOD=%%G"
if not defined MONGOD for /d %%D in ("C:\Program Files\MongoDB\Server\*") do if exist "%%D\bin\mongod.exe" set "MONGOD=%%D\bin\mongod.exe"
if defined MONGOD (
    > "windows\mongod.path" echo %MONGOD%
    echo Using %MONGOD%
) else (
    echo MongoDB was not found. Install MongoDB Community Server, then rerun.
    goto :fail
)

if not exist "data\mongo" mkdir "data\mongo"

echo.
echo ============================================
echo  Setup complete.
echo  Double-click windows\Start-Ventory.bat
echo  The UI opens at http://127.0.0.1:8001/
echo ============================================
pause
exit /b 0

:fail
echo.
echo Setup stopped. Fix the message above and rerun windows\Setup-Ventory.bat.
pause
exit /b 1
