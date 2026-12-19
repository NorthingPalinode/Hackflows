@echo off
setlocal
cd /d "%~dp0"
set "REPO_ROOT=%~dp0..\.."

set "PY_EXE="
if exist "%REPO_ROOT%\.venv\Scripts\python.exe" (
    set "PY_EXE=%REPO_ROOT%\.venv\Scripts\python.exe"
) else if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY_EXE=venv\Scripts\python.exe"
) else if exist "D:\QingdaoDoorHouse\LocalAiServer\venv\Scripts\python.exe" (
    set "PY_EXE=D:\QingdaoDoorHouse\LocalAiServer\venv\Scripts\python.exe"
) else (
    set "PY_EXE=python"
)

if "%PINEACAM_PASSWORD%"=="" (
    echo [PineaCamBridge] PINEACAM_PASSWORD not set; using factory default password.
    echo [PineaCamBridge] Tip: set PINEACAM_PASSWORD=your_password before running if changed on device.
)

echo [PineaCamBridge] Using Python: %PY_EXE%
echo [PineaCamBridge] Starting bridge on http://127.0.0.1:8768 (host 10.6.178.1, fallback 10.6.179.1)...
"%PY_EXE%" pineacam_bridge.py --host 10.6.178.1 --port 8768 %*
endlocal
