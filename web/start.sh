#!/bin/bash
# Starts the web app. Usage: ./start.sh full|team   (the .command files call this)
cd "$(dirname "$0")"
EDITION="${1:-full}"
PORT=8765; [ "$EDITION" = "team" ] && PORT=8766
stop() { echo; read -r -p "Press Enter to close."; exit 1; }

if [ ! -x ".venv/bin/python" ]; then
  echo "First run: setting up Python. This needs the internet and takes a few minutes..."
  if command -v python3.11 >/dev/null 2>&1; then python3.11 -m venv .venv
  elif command -v conda >/dev/null 2>&1; then conda create -y -q -p ./.venv python=3.11
  else echo "Python 3.11 was not found. Install it from https://www.python.org/downloads/release/python-3119/ and try again."; stop
  fi
  ./.venv/bin/python -m pip install -q -r backend/requirements.txt || { echo "Python setup failed. Check your internet connection, delete the .venv folder and try again."; stop; }
fi

if [ ! -f "frontend/dist/index.html" ]; then
  echo "First run: building the web pages..."
  command -v npm >/dev/null 2>&1 || { echo "Node.js was not found. Install the LTS version from https://nodejs.org and try again."; stop; }
  (cd frontend && npm install --no-audit --no-fund && npm run build) || { echo "Building the web pages failed."; stop; }
fi

echo "Palpation Review ($EDITION edition) is running at http://localhost:$PORT"
echo "Leave this window open. Close it (or press Ctrl+C) to stop the app."
(sleep 1.5; open "http://localhost:$PORT" 2>/dev/null || xdg-open "http://localhost:$PORT" 2>/dev/null) &
PALP_EDITION="$EDITION" ./.venv/bin/python -m uvicorn backend.app:app --port "$PORT" --log-level warning
