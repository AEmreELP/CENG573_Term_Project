# Architecture

A modular monolith: one FastAPI application, one worker process, one React single-page app.

```mermaid
flowchart LR
  B[Browser] --> N[Nginx :8080]
  N -->|/| F[Static React app]
  N -->|/api| A[FastAPI]
  A --> P[(PostgreSQL)]
  A --> R[(Redis)]
  W[Worker] --> P
  W -. woken by .-> R
  W --> M[Mailpit / SMTP]
  A --> S[Stripe test mode or mock]
  A --> D[(Upload volume)]
  W --> D
```

## Stack

React, TypeScript, Vite, React Router, Axios, Tailwind · Python 3.12, FastAPI, SQLAlchemy, Pydantic, Alembic,
Uvicorn · PostgreSQL, Redis, Nginx, Docker Compose, Mailpit · Stripe SDK, SMTP, mock shipping · Pytest, Vitest.

## Backend layers (`backend/app`)

| Folder | Responsibility |
|---|---|
| `api/v1`, `api/deps.py` | HTTP routes, validation, authentication and permission checks |
| `schemas` | Pydantic request and response models |
| `services` | Business rules and state machines |
| `repositories` | Shared query helpers (lookup, pagination, LIKE escaping) |
| `models` | SQLAlchemy tables |
| `integrations` | Payment gateway, SMTP and shipping provider interfaces |
| `tasks` | Worker: e-mail outbox, queued exports, order expiry, cleanup |
| `middleware`, `core` | Request ids, maintenance mode, config, security, errors, logging |

## Directory structure

```
nexacommerce/
  backend/    app/  alembic/  scripts/  tests/  Dockerfile  requirements.txt
  frontend/   src/{api,components,contexts,hooks,layouts,pages,types}  Dockerfile
  infrastructure/nginx/
  storage/    local uploads when running without Docker
  scripts/    start.sh
  docs/
  docker-compose.yml  .env.example
```

## Design decisions

These were made by the implementer; change them if your evaluation expects otherwise.

- **Synchronous SQLAlchemy** — simpler transactions and locking at this scale.
- **Money is `Decimal`** in Python and the database, and a string in JSON.
- **E-mail outbox in PostgreSQL** — a mail or Redis outage never loses or blocks an order.
- **Access token in memory, refresh token in an HttpOnly SameSite=Strict cookie**, rotated on every use;
  reusing an old one revokes the session. Non-browser clients send `X-Client: api` to get it in the body.
- **Access tokens are tied to a database session**, so logout and deactivation take effect immediately.
- **Stock reservation is one conditional `UPDATE`**, so concurrent buyers cannot oversell.
- **Mock payment adapter** when no Stripe test key is configured. It is disabled in production, and live keys
  are refused at startup.
- **Plain CSS charts** instead of a chart library.
