#!/usr/bin/env sh
set -e

echo "[NexaCommerce] Applying Alembic database migrations..."
alembic upgrade head

echo "[NexaCommerce] Ensuring deterministic synthetic demonstration data..."
python scripts/seed_data.py

echo "[NexaCommerce] Starting FastAPI Uvicorn server on 0.0.0.0:8000..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header
