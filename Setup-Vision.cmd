@echo off
rem Startet den Einrichtungsassistenten erneut (API-Keys, Name, E-Mail, Kalender ...)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Bitte zuerst Install-Vision.cmd ausfuehren. / Please run Install-Vision.cmd first.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m vision setup
echo.
echo Fertig / Done. Vision neu starten / restart Vision: right-click the orb - Quit, then the Vision desktop shortcut.
pause
