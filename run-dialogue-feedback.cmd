@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "ROOT=%~dp0"
set "PYTHONUTF8=1"
set "HACKFLOWS_AUTO=1"
set "HACKFLOWS_AR=1"
set "CAM_PASSWORD_FILE=%USERPROFILE%\.hackflows\cam-password.dpapi"

if not exist "%ROOT%run.cmd" (
  echo Hackflows optimized project not found: %ROOT%
  pause
  exit /b 1
)
if not exist "%CAM_PASSWORD_FILE%" (
  echo Encrypted PineaCam password file not found: %CAM_PASSWORD_FILE%
  pause
  exit /b 1
)

for /f "usebackq delims=" %%P in (`powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$path = '%CAM_PASSWORD_FILE%'; $secure = (ConvertTo-SecureString -String (Get-Content -LiteralPath $path -Raw).Trim()); $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure); try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }"`) do set "KNOCK_CAM_PASSWORD=%%P"
if not defined KNOCK_CAM_PASSWORD (
  echo Could not decrypt the PineaCam password for this Windows user.
  pause
  exit /b 1
)
set "PINEACAM_PASSWORD=%KNOCK_CAM_PASSWORD%"
set "SERVO_PORT=COM5"

echo Starting Hackflows dialogue-feedback capture mode
 echo Project: %ROOT%
 echo Browser mode: automatic flow + AR photo handoff + dialogue feedback
 echo Servo port: %SERVO_PORT%
 echo Close this window or press Ctrl+C to stop the service.

rem Start the optional AI service. It is harmless if its Python dependencies are unavailable.
if exist "%ROOT%photobooth\LocalAiServer\start_server.bat" (
  start "Hackflows AR AI" /D "%ROOT%photobooth\LocalAiServer" cmd /k call start_server.bat
)

rem Unity is optional in this checkout. Open the project when a Unity 6 editor is installed.
set "UNITY_EXE="
for /f "delims=" %%U in ('powershell.exe -NoProfile -Command "$c=@('C:\Program Files\Unity\Hub\Editor\6000.0.85f2\Editor\Unity.exe'); foreach($x in $c){ if(Test-Path -LiteralPath $x){ Write-Output $x; break } }"') do set "UNITY_EXE=%%U"
if defined UNITY_EXE (
  start "Hackflows Unity AR" "%UNITY_EXE%" -projectPath "%ROOT%photobooth\UnityApp" -executeMethod QingdaoDoorHouse.EditorTools.SandwichDemoMenu.LaunchSandwichDemo
) else (
  echo Unity 6000.0.85f2 was not found. The web flow will use its built-in AR-safe fallback.
)

call "%ROOT%run.cmd" --board --servo-port "%SERVO_PORT%"
set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo Hackflows dialogue-feedback mode stopped with code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%