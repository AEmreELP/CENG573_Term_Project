#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== NexaCommerce Local Development Startup ==="
cd "$ROOT_DIR/backend"
./.venv/bin/alembic upgrade head
./.venv/bin/python3.12 scripts/seed_data.py

echo "Starting FastAPI backend on http://127.0.0.1:8000 ..."
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-server-header &
BACKEND_PID=$!

trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

cd "$ROOT_DIR/frontend"
echo "Starting Vite React frontend on http://127.0.0.1:5173 ..."
npm run dev
