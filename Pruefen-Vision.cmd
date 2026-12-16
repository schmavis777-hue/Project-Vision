@echo off
rem Prueft alle KI-Anbieter, Sprache und Werkzeuge
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Bitte zuerst Install-Vision.cmd ausfuehren. / Please run Install-Vision.cmd first.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m vision doctor
pause
