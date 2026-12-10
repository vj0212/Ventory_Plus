@echo off
setlocal
cd /d "%~dp0.."
if not exist ".dev\benchmark\Scripts\python.exe" (
    py -3.11 -m venv ".dev\benchmark"
    if errorlevel 1 goto :failed
)
".dev\benchmark\Scripts\python.exe" -m pip install -q -r pipeline\requirements-benchmark.txt
if errorlevel 1 goto :failed
".dev\benchmark\Scripts\python.exe" pipeline\scripts\benchmark.py
if errorlevel 1 goto :failed
pause
exit /b 0
:failed
echo Benchmark failed. Check Python 3.11 and the install output above.
pause
exit /b 1
