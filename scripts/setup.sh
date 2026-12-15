#!/usr/bin/env bash
# One-time setup: installs backend and frontend dependencies and creates the database.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Backend =="
python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip -q
backend/.venv/bin/pip install -r backend/requirements.txt -q
if [ ! -f backend/.env ]; then
  cp .env.example backend/.env
  SECRET=$(backend/.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))")
  sed -i.bak "s|^SECRET_KEY=.*|SECRET_KEY=${SECRET}|" backend/.env && rm -f backend/.env.bak
  echo "Created backend/.env with a fresh SECRET_KEY"
fi
(cd backend && .venv/bin/alembic upgrade head)

echo "== Frontend =="
(cd frontend && npm install)
echo "Setup complete. Start the app with: scripts/dev.sh"
