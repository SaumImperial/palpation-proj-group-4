#!/bin/bash
# Mac: double-click this file to start the app. The first run sets everything up (a few minutes).
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "First run: setting up. This needs an internet connection and takes a few minutes..."
  PY=""
  for candidate in python3.11 /opt/homebrew/bin/python3.11 /usr/local/bin/python3.11; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
  if [ -n "$PY" ]; then
    "$PY" -m venv .venv
  elif command -v conda >/dev/null 2>&1; then
    conda create -y -q -p ./.venv python=3.11
  else
    echo
    echo "Python 3.11 was not found."
    echo "Install it from https://www.python.org/downloads/release/python-3119/ and double-click this file again."
    read -r -p "Press Enter to close."
    exit 1
  fi
  ./.venv/bin/python -m pip install -q -r requirements.txt || {
    echo "Setup failed. Check your internet connection, delete the .venv folder and try again."
    read -r -p "Press Enter to close."
    exit 1
  }
fi

./.venv/bin/python main.py "$@"
