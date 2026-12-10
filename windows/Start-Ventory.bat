@echo off
REM Double-click to start MongoDB + the FastAPI backend and open the UI in your browser.
setlocal
cd /d "%~dp0.."
set "ROOT=%CD%"

if not exist "backend\.venv\Scripts\python.exe" goto :setup
if not exist "frontend\dist\index.html" goto :setup
if not exist "backend\.env" copy "backend\.env.example" "backend\.env" >nul
if not exist "data\mongo" mkdir "data\mongo"

set "MONGOD="
if exist "windows\mongod.path" set /p MONGOD=<"windows\mongod.path"
if not defined MONGOD (
    for %%P in (mongod.exe) do if not defined MONGOD set "MONGOD=%%~$PATH:P"
)
if not defined MONGOD if exist "C:\Program Files\MongoDB\Server\8.0\bin\mongod.exe" set "MONGOD=C:\Program Files\MongoDB\Server\8.0\bin\mongod.exe"
if not defined MONGOD goto :nomongo

REM Train the three stores sequentially so an 8 GB laptop stays comfortable.
if not defined VENTORY_BOOT_CONCURRENCY set "VENTORY_BOOT_CONCURRENCY=1"
if not defined VENTORY_FAST_BOOT set "VENTORY_FAST_BOOT=1"
if not defined APP_PUBLIC_URL set "APP_PUBLIC_URL=http://127.0.0.1:8001"

"backend\.venv\Scripts\python.exe" -c "from pymongo import MongoClient; MongoClient('mongodb://127.0.0.1:27017', serverSelectionTimeoutMS=1500).admin.command('ping')" >nul 2>&1
if not errorlevel 1 goto :backend
start "Ventory Mongo" /min "%MONGOD%" --dbpath "%ROOT%\data\mongo" --bind_ip 127.0.0.1 --port 27017 --logpath "%ROOT%\data\mongo\mongod.log" --logappend
"backend\.venv\Scripts\python.exe" -c "from pymongo import MongoClient; MongoClient('mongodb://127.0.0.1:27017', serverSelectionTimeoutMS=20000).admin.command('ping')"
if errorlevel 1 (
    echo Could not reach MongoDB. See data\mongo\mongod.log.
    pause
    exit /b 1
)

:backend
start "Ventory Backend" /min /D "%ROOT%\backend" "%ROOT%\backend\.venv\Scripts\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8001

REM Wait until FastAPI answers (it may still be training; the UI shows "connecting").
for /l %%I in (1,1,120) do (
    curl -sf http://127.0.0.1:8001/api/health >nul 2>&1 && goto :open
    timeout /t 1 /nobreak >nul
)
echo The local API did not respond on port 8001. Check the Ventory Backend window.
pause
exit /b 1

:open
if not defined CI start "" "http://127.0.0.1:8001/"
exit /b 0

:setup
echo.
echo Ventory is not set up yet. Double-click windows\Setup-Ventory.bat first.
echo.
pause
exit /b 1

:nomongo
echo.
echo MongoDB was not found. Run windows\Setup-Ventory.bat or install MongoDB Community Server.
echo.
pause
exit /b 1
