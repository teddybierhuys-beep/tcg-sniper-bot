#!/bin/sh
# Runs migrations, starts the API on localhost and the website on $PORT.
# If either process stops, the container stops so Render restarts it.
set -e
cd /app/backend
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 &
API=$!
cd /app/frontend
node node_modules/next/dist/bin/next start -p "${PORT:-10000}" &
WEB=$!
while kill -0 "$API" 2>/dev/null && kill -0 "$WEB" 2>/dev/null; do sleep 5; done
echo "A process stopped; exiting so the service restarts." >&2
kill "$API" "$WEB" 2>/dev/null || true
exit 1
