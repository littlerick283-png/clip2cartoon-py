@echo off
setlocal
title Cartoon Maker
cd /d "%~dp0"

rem ---- find a real Python 3.10+ (skips the Microsoft Store placeholder) ----
set "PY="
call :try py -3
if not defined PY call :try python
if not defined PY call :try python3
if not defined PY (
  echo.
  echo  Python 3.10 or newer was not found.
  echo  1. Download it from https://www.python.org/downloads/
  echo  2. In the installer, tick "Add python.exe to PATH", then click Install Now.
  echo  3. Close this window and double-click this file again.
  echo.
  pause
  exit /b 1
)

rem ---- first run (or after an update): install the few packages it needs ----
fc /b requirements.txt .installed >nul 2>nul
if errorlevel 1 (
  echo First run: installing what this needs. This only happens once...
  %PY% -m pip --version >nul 2>nul || %PY% -m ensurepip --upgrade >nul 2>nul
  %PY% -m pip install --quiet --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo.
    echo Install failed. Copy the text above and send it to Claude.
    pause
    exit /b 1
  )
  copy /y requirements.txt .installed >nul
)

echo Opening Cartoon Maker... (keep this black window open while it works)
%PY% app.py %*
if errorlevel 1 pause
exit /b 0

:try
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0
