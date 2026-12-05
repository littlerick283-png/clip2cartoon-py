@echo off
setlocal
title Install Extras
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

echo Installing the optional extras (face tracking, camera-cut and beat detection).
echo This can take a few minutes. The main app keeps working even if some of these fail.
echo.
set "FAILED="
for %%P in (opencv-python mediapipe scenedetect librosa) do (
  echo  - %%P
  %PY% -m pip install --quiet --disable-pip-version-check %%P || set "FAILED=1"
)
echo.
%PY% -c "import importlib.util as u; [print('  ', m.ljust(12), 'OK' if u.find_spec(m) else 'not installed') for m in ('cv2','mediapipe','scenedetect','librosa')]"
echo.
if defined FAILED (
  echo Some extras did not install, usually because your Python version is too new for them.
  echo Everything else still works. Python 3.12 is the safest version for all extras.
) else (
  echo All extras installed.
)
pause
exit /b 0

:try
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0
