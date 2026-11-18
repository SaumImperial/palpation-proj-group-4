@echo off
rem Windows: double-click this file to start the app. The first run sets everything up.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up. This needs an internet connection and takes a few minutes...
  py -3.11 -m venv .venv
  if errorlevel 1 (
    echo.
    echo Python 3.11 was not found. Install it from https://www.python.org/downloads/release/python-3119/
    echo Tick "Add python.exe to PATH" in the installer, then double-click this file again.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
  if errorlevel 1 (
    echo Setup failed. Check your internet connection, delete the .venv folder and try again.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
