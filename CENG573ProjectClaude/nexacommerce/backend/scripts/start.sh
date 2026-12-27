#!/bin/sh
# Migrate, seed (idempotent) and serve. Forwarded headers are trusted because only Nginx can reach this port.
set -e
alembic upgrade head
python -m scripts.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
