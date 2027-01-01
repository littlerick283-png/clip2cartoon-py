@echo off
setlocal
title Cartoon Studio
cd /d "%~dp0"

set "PY=runtime\python\python.exe"
if exist "%PY%" goto run

rem ---- no bundled Python (running from the source code): use the PC's own ----
set "PY="
call :try py -3
if not defined PY call :try python
if not defined PY call :try python3
if not defined PY (
  echo.
  echo  Python was not found. Download the ready-to-run zip instead,
  echo  or install Python 3.10+ from https://www.python.org/downloads/
  echo  ^(tick "Add python.exe to PATH"^) and double-click this file again.
  echo.
  pause
  exit /b 1
)
fc /b requirements.txt .installed >nul 2>nul
if errorlevel 1 (
  echo First run: installing what this needs. This only happens once...
  %PY% -m pip install --quiet --disable-pip-version-check -r requirements.txt faster-whisper
  if errorlevel 1 ( echo Install failed. & pause & exit /b 1 )
  copy /y requirements.txt .installed >nul
)

:run
echo.
echo   Cartoon Studio is starting. Your browser will open in a moment.
echo   Keep this window open while you make videos. Close it to quit.
echo.
"%PY%" studio.py %*
if errorlevel 1 pause
exit /b 0

:try
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0
