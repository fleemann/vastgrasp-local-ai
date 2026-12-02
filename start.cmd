@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto compose
py -3 setup.py %*
goto done
:compose
if not "%~1"=="" (
  echo Fuer Optionen auf diesem Rechner bitte Python 3 installieren.
  exit /b 2
)
docker compose up --detach --build --wait
:done
if errorlevel 1 (
  echo Start fehlgeschlagen. Bitte die Meldung oben pruefen.
  pause
  exit /b 1
)
echo Lokaler Start abgeschlossen.
