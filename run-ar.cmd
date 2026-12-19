@echo off
setlocal
cd /d "%~dp0"
echo [Hackflows AR] This starts the optional local PineaCam bridge and AI service.
echo [Hackflows AR] Do not run it while run-cam.cmd is holding the same camera.
start "Hackflows PineaCam bridge" /D "%~dp0photobooth\LocalAiServer" cmd /k start_pineacam_bridge.bat
start "Hackflows AR AI" /D "%~dp0photobooth\LocalAiServer" cmd /k start_server.bat
echo [Hackflows AR] Open photobooth\UnityApp in Unity 6000.0.85f2 and press Play.
endlocal
