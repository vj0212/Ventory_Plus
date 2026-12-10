@echo off
setlocal
cd /d "%~dp0.."
if not exist ".dev\replay\Scripts\python.exe" (
    py -3.11 -m venv ".dev\replay"
    if errorlevel 1 goto :failed
)
".dev\replay\Scripts\python.exe" -m pip install -q -r pipeline\requirements-replay.txt
if errorlevel 1 goto :failed
if not defined VENTORY_FAST_BOOT set "VENTORY_FAST_BOOT=1"
set "HOURS=%~1"
if not defined HOURS set "HOURS=24"
".dev\replay\Scripts\python.exe" pipeline\scripts\run_local_dbt.py --dbt ".dev\replay\Scripts\dbt.exe" --hours "%HOURS%"
if errorlevel 1 goto :failed
pause
exit /b 0
:failed
echo Replay failed. See the diagnostic above.
pause
exit /b 1
