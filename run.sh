#!/usr/bin/env bash
# Start the backend and frontend together; Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"

BACKEND_PORT="${BACKEND_PORT:-8001}"
FRONTEND_PORT="${FRONTEND_PORT:-8501}"
export BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}"

venv/bin/uvicorn main:app --app-dir backend --host 127.0.0.1 --port "$BACKEND_PORT" &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null' EXIT

venv/bin/streamlit run frontend/app.py --server.address 127.0.0.1 --server.port "$FRONTEND_PORT"
