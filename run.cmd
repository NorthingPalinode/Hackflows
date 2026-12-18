@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" tools\launch.py %*
) else (
    py -3 tools\launch.py %*
)
if errorlevel 1 pause
