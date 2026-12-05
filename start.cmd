@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Der Geraetecheck braucht Python 3. Alternativ den nativen VastGrasp-Installer verwenden.
  exit /b 2
)
py -3 setup.py %*
exit /b %errorlevel%
