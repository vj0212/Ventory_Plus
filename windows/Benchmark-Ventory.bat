@echo off
setlocal EnableExtensions
pushd "%~dp0.." || exit /b 1
py -3.11 -c "import sys" >nul 2>&1
if errorlevel 1 goto :python
py -3.11 scripts\local_run.py benchmark %*
goto :done
:python
python -c "import sys" >nul 2>&1
if errorlevel 1 goto :missing
python scripts\local_run.py benchmark %*
:done
set "result=%errorlevel%"
popd
if not defined CI pause
exit /b %result%
:missing
echo Install 64-bit Python 3.11 and reopen this launcher.
popd
if not defined CI pause
exit /b 1
