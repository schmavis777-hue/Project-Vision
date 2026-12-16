@echo off
rem Startet den Einrichtungsassistenten erneut (API-Keys, Name, E-Mail, Kalender ...)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Bitte zuerst Install-Vision.cmd ausfuehren.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m vision setup
echo.
echo Fertig. Vision bitte neu starten (Rechtsklick auf die Kugel - Beenden, dann Desktop-Verknuepfung Vision).
pause
