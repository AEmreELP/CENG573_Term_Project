#!/usr/bin/env sh
set -e

echo "[NexaCommerce] Checking database connectivity..."
python3 - <<'PY'
import sys, time
from app.core.database import check_db_ready

for attempt in range(30):
    if check_db_ready():
        print(f"[NexaCommerce] Database connection ready (attempt {attempt + 1}).")
        sys.exit(0)
    time.sleep(1.5)

print("[NexaCommerce] Database failed to respond within timeout.", file=sys.stderr)
sys.exit(1)
PY

echo "[NexaCommerce] Running Alembic migrations..."
alembic upgrade head

if [ "${SEED_DEMO_DATA:-true}" = "true" ]; then
  echo "[NexaCommerce] Running deterministic synthetic seed..."
  python3 scripts/seed_data.py
fi

echo "[NexaCommerce] Starting Uvicorn API server on 0.0.0.0:8000..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header
