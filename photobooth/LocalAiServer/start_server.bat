@echo off
setlocal
cd /d "%~dp0"
set "REPO_ROOT=%~dp0..\.."

set "PY_EXE="
if exist "%REPO_ROOT%\.local\ar-tests\Scripts\python.exe" (
    set "PY_EXE=%REPO_ROOT%\.local\ar-tests\Scripts\python.exe"
) else if exist "%REPO_ROOT%\.venv\Scripts\python.exe" (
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

echo [LocalAiServer] Using Python: %PY_EXE%
echo [LocalAiServer] Starting FastAPI server on http://127.0.0.1:8000 ...
"%PY_EXE%" -m uvicorn server:app --host 127.0.0.1 --port 8000
endlocal
