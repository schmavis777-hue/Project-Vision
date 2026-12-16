@echo off
rem Startet Vision als Desktop-Widget + Tray-Icon (ohne Konsolenfenster).
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" -m vision desktop
) else (
  echo Bitte zuerst Install-Vision.cmd ausfuehren. / Please run Install-Vision.cmd first.
  pause
)
