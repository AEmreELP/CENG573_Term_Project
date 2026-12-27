#!/usr/bin/env sh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$ROOT_DIR"

if [ ! -f .env ]; then
  echo "[NexaCommerce] Creating local .env from .env.example..."
  cp .env.example .env
fi

echo "[NexaCommerce] Building and starting Docker Compose stack..."
docker compose up --build -d

echo ""
echo "=============================================================="
echo "NexaCommerce Local Stack Running"
echo "Storefront & Dashboards (Nginx): http://localhost:8080"
echo "OpenAPI / Swagger UI:            http://localhost:8080/docs"
echo "Mailpit Local Email UI:          http://localhost:8025"
echo "=============================================================="
