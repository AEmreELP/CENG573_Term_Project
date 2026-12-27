#!/bin/sh
# Creates .env with random secrets on first run, then builds and starts the stack.
set -e
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  cp .env.example .env
  for name in APP_SECRET_KEY JWT_SECRET_KEY POSTGRES_PASSWORD; do
    value=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
    sed -i.bak "s|^$name=.*|$name=$value|" .env
  done
  rm -f .env.bak
fi
docker compose up --build -d
echo "Store: http://localhost:8080   API docs: http://localhost:8080/api/docs   Mail: http://localhost:8025"
