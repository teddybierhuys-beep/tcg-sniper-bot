#!/usr/bin/env bash
# Starts the backend (port 8000) and frontend (port 3000). Press Ctrl+C to stop both.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && .venv/bin/alembic upgrade head)
(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null' EXIT
cd frontend && npm run dev
