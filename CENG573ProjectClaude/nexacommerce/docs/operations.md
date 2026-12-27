# Installation, running, testing, troubleshooting

## With Docker (not verified, see checklist.md)

```
./scripts/start.sh
```

Store http://localhost:8080 · API docs http://localhost:8080/api/docs · Mail http://localhost:8025

The backend container runs `alembic upgrade head`, then the idempotent seed, then Uvicorn.
Stop with `docker compose down`; add `-v` to delete the database and uploads.

## Without Docker

Needs Python 3.12, Node 22, PostgreSQL 16, Redis. Mailpit (or any SMTP sink) is optional.

```
cd backend
python3.12 -m venv venv && . venv/bin/activate && pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/nexa
export UPLOAD_DIRECTORY=../storage SMTP_HOST=localhost SMTP_PORT=1025 FRONTEND_URL=http://localhost:5173
export CORS_ALLOWED_ORIGINS=http://localhost:5173
export PAYMENT_SUCCESS_URL=$FRONTEND_URL/payment/success PAYMENT_CANCEL_URL=$FRONTEND_URL/payment/failure
alembic upgrade head          # migration
python -m scripts.seed        # seed
uvicorn app.main:app --port 8000
python -m app.tasks.worker    # second terminal, same environment
cd ../frontend && npm ci && npm run dev    # third terminal
```

## Demo accounts (password `DemoPass123!`, synthetic data)

`superadmin@nexacommerce.example`, `admin1@…`, `admin2@…`, `customer1@…` to `customer10@…`

Coupons: WELCOME10, SAVE5, BOOKS15, LIMITED50, EXPIRED20 (expired on purpose).

## Tests

```
createdb nexa_test
cd backend && TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/nexa_test pytest
cd frontend && npm test && npm run build
```

The test database name must end in `_test`; it is wiped.

## Troubleshooting

| Symptom | Check |
|---|---|
| Backend refuses to start | A live Stripe key, or default secrets with `APP_ENV=production` |
| No e-mails | Is the worker running? Are SMTP_HOST and SMTP_PORT right? |
| "Verify your email" at checkout | Open the link in Mailpit, or use a seeded customer |
| Login returns 429 or `account_locked` | Wait, or unlock under Admin → Customers |
| Uploads fail | UPLOAD_DIRECTORY must be writable by backend and worker |
| Exports stay queued | The worker is not running |
| Port in use | Change the published port in `docker-compose.yml` and the URL variables |
