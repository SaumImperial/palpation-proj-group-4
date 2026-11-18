@echo off
rem Windows: double-click to start the full edition.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up Python. This needs the internet and takes a few minutes...
  py -3.11 -m venv .venv || (echo Python 3.11 was not found. Install it from python.org and try again. & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install -q -r backend\requirements.txt || (echo Python setup failed. & pause & exit /b 1)
)
if not exist "frontend\dist\index.html" (
  echo First run: building the web pages...
  pushd frontend
  call npm install --no-audit --no-fund && call npm run build
  if errorlevel 1 (echo Building failed. Is Node.js installed? Get the LTS version from nodejs.org & popd & pause & exit /b 1)
  popd
)
echo Palpation Review (full edition) is running at http://localhost:8765
echo Leave this window open. Close it to stop the app.
start "" http://localhost:8765
set PALP_EDITION=full
".venv\Scripts\python.exe" -m uvicorn backend.app:app --port 8765 --log-level warning
pause
