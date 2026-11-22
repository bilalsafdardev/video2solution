#!/usr/bin/env bash
# Start video2solution on demand. Ctrl+C stops it. Nothing runs in the background.
set -euo pipefail
cd "$(dirname "$0")"
unset VS_LIBRARY
PORT="${V2S_PORT:-8765}"
if command -v ss >/dev/null && ss -ltn | grep -q ":$PORT "; then
  echo "Port $PORT is already in use. Stop the other server first." >&2
  exit 1
fi
( sleep 1; xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true ) &
trap 'echo; echo "Stopped. (browser may stay open; just close the tab.)"' INT TERM
echo "Starting video2solution → http://127.0.0.1:$PORT"
echo "Press Ctrl+C to stop."
python3 server.py
