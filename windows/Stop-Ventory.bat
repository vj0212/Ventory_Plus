@echo off
REM Stop the backend and MongoDB windows started by Start-Ventory.bat.
taskkill /FI "WINDOWTITLE eq Ventory Backend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Ventory Mongo*" /T /F >nul 2>&1
echo Ventory stopped.
timeout /t 2 /nobreak >nul
