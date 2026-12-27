# NexaCommerce — Full-Stack E-Commerce and Management Platform

NexaCommerce is a complete, database-driven full-stack commercial e-commerce and enterprise management web application built for isolated local development and academic software engineering evaluation.

## 1. Project Overview & Key Capabilities

- **Public Storefront**: Responsive React + TypeScript + Tailwind CSS storefront with 17 public pages (Homepage, Catalog, Category views, Search results, Product Details with gallery/variants/attributes/verified reviews, Guest & Authenticated Persistent Cart, 3-Step Checkout, Payment Outcomes, Auth flows, Support Contact, Policies, and 404).
- **Customer Account Portal (`/account`)**: Profile & avatar upload, password & optional TOTP 2FA, active session management, shipping/billing addresses, order tracking, standalone PDF 1.4 invoice downloads, self-service cancellations & return requests, wishlist, review management, refund tracking, support tickets, notification inbox & preferences, and personal activity trail.
- **Administration Dashboard (`/admin`)**: Real-time KPIs, SVG revenue trend & status distribution charts, low-stock alerts, CRUD management for products, categories, variants, inventory, customer accounts, orders, payments, partial/full refunds, return inspections, coupons, promotions, review moderation, support desk replies, CSV product/inventory imports, CSV/JSON exports, and operational logs.
- **Super Administration Console (`/superadmin`)**: Administrator provisioning, role & permission matrix management, system settings (tax, shipping, email, payment, feature flags, global maintenance mode), masked external integration settings, cross-user active session revocation, financial reconciliation reports, background cleanup execution, and system-wide audit trail explorer.

---

## 2. Mandatory Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript 5.7, Vite 6, React Router v6, Axios, Tailwind CSS v4, Lucide Icons, Vitest + React Testing Library |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic v2 (`pydantic-settings`), Alembic, Uvicorn, PyJWT, `bcrypt`, `pyotp` |
| **Infrastructure** | PostgreSQL 16, Redis 7 (with resilient in-memory TTL fallback), Nginx 1.27 reverse proxy, Mailpit local SMTP, Docker & Docker Compose |
| **Integrations** | Official `stripe` Python SDK (test mode) + built-in `MockPaymentAdapter`, SMTP transactional email templates, `MockShippingIntegration` |

---

## 3. Project Structure

```text
nexacommerce/
├── .env.example                       # Complete environment variable template (placeholders only)
├── docker-compose.yml                 # postgres, redis, mailpit, backend, frontend, nginx
├── scripts/run_local_dev.sh           # Local macOS startup script (no Docker required)
├── infrastructure/nginx/nginx.conf    # Reverse proxy routing /api, /media, /docs, and SPA /
├── storage/
│   ├── public/products/               # Publicly served product artwork (/media/products/*)
│   └── private/{avatars,support,returns,exports}/  # Auth- & ownership-protected files
├── backend/
│   ├── Dockerfile
│   ├── alembic.ini & alembic/         # Database migration scripts (49 tables)
│   ├── requirements.txt
│   ├── scripts/{entrypoint.sh,seed_data.py}
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory, CORS, health/ready, routers
│   │   ├── api/v1/                    # auth, users, products, cart, orders, payments, files, support, admin, superadmin
│   │   ├── core/                      # config, database, security, deps (RBAC), exceptions
│   │   ├── models/                    # 49 SQLAlchemy models (iam, customer, catalog, commerce, finance, admin)
│   │   ├── schemas/                   # Strict Pydantic v2 request/response schemas
│   │   ├── services/                  # Transactional business logic & audit logging
│   │   ├── integrations/              # Stripe/Mock gateway, Redis resilient cache, SMTP/Mailpit, Shipping
│   │   ├── middleware/                # X-Request-ID, upload size guard, maintenance mode, security headers
│   │   ├── tasks/                     # Expired session, cart, stock reservation & notification retry tasks
│   │   └── utils/pdf_generator.py     # Dependency-free PDF 1.4 commercial invoice generator
│   └── tests/                         # Comprehensive Pytest integration suite
├── frontend/
│   ├── Dockerfile & nginx.spa.conf
│   ├── package.json & vite.config.ts
│   └── src/
│       ├── api/client.ts              # Axios client with JWT refresh rotation & X-Guest-Token
│       ├── contexts/                  # AuthContext, CartContext, ToastContext
│       ├── components/                # Navbar, Footer, ProductCard, Gallery, FilterSidebar, ModalDialog, Charts
│       ├── pages/                     # 17 Public pages + Customer, Admin, and SuperAdmin portals
│       └── __tests__/                 # Vitest component test suite
└── docs/
    ├── ARCHITECTURE_AND_WORKFLOWS.md  # System architecture & Mermaid workflow diagrams
    ├── DATABASE_ERD.md                # 49-table Entity Relationship Diagram & schema guide
    └── API_AND_RBAC_REFERENCE.md      # Full /api/v1 endpoint reference, RBAC matrix & business rules
```

---

## 4. Installation & Execution Instructions

### Option A — Full Containerized Stack via Docker Compose (PostgreSQL + Redis + Mailpit + Nginx)

1. Copy the environment template:
   ```bash
   cd nexacommerce
   cp .env.example .env
   ```
2. Build and launch all 6 services:
   ```bash
   docker compose up --build -d
   ```
   On startup, `backend/scripts/entrypoint.sh` automatically waits for PostgreSQL readiness, runs `alembic upgrade head`, seeds deterministic demo data (`scripts/seed_data.py`), and starts Uvicorn.
3. Access local endpoints:
   - **Storefront & Dashboards (via Nginx)**: http://localhost:8080
   - **FastAPI Swagger UI**: http://localhost:8080/docs (or http://localhost:8000/docs)
   - **Health & Readiness Checks**: http://localhost:8080/health and http://localhost:8080/ready
   - **Mailpit Local Email Inbox**: http://localhost:8025

### Option B — Native Local Execution on macOS (Without Docker)

When running directly on macOS without Docker/PostgreSQL daemons installed, NexaCommerce automatically falls back to a persistent local SQLite relational database (`nexacommerce_local.db`), resilient in-memory TTL cache when Redis is offline, and local DB notification logging when Mailpit SMTP is offline.

1. **Backend Setup, Migration, Seeding & Startup**:
   ```bash
   cd nexacommerce/backend
   python3.12 -m venv .venv
   ./.venv/bin/pip install -r requirements.txt
   ./.venv/bin/alembic upgrade head
   ./.venv/bin/python3.12 scripts/seed_data.py
   ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
2. **Frontend Setup & Dev Server** (in a second terminal):
   ```bash
   cd nexacommerce/frontend
   npm install
   npm run dev
   ```
   Open http://localhost:5173 (Vite proxies `/api` and `/media` to `http://localhost:8000`).

---

## 5. Synthetic Demonstration Accounts (Local Academic Evaluation Only)

> **IMPORTANT**: All credentials below are **100% synthetic demonstration accounts** generated by `backend/scripts/seed_data.py` exclusively for local academic testing. Never reuse demonstration passwords in any non-local environment.

| Role | Email Address | Demonstration Password | Scope |
| --- | --- | --- | --- |
| **Super Administrator** | `superadmin@nexacommerce.local` | `DemoSuperAdmin123!` | `/superadmin`, `/admin`, full platform governance |
| **Administrator (Ops)** | `admin.ops@nexacommerce.local` | `DemoAdmin123!` | `/admin` operations, orders, refunds, support |
| **Administrator (Catalog)** | `admin.catalog@nexacommerce.local` | `DemoAdmin123!` | `/admin` products, categories, inventory, CSV import |
| **Customers (10 seeded)** | `customer1@nexacommerce.local` … `customer10@nexacommerce.local` | `DemoCustomer123!` | Storefront checkout, `/account` portal, reviews, returns |

Sample seeded coupon codes: `WELCOME10` (10% off \$50+), `SAVE25` (\$25 off \$150+), `TECH15` (15% off Electronics \$80+), `HOME20` (\$20 off Home Accessories \$100+), `VIP50` (\$50 off \$350+).

---

## 6. Environment Variables Reference (`.env.example`)

| Variable | Default / Example | Description |
| --- | --- | --- |
| `APP_NAME` | `NexaCommerce` | Display name used in OpenAPI metadata and email templates |
| `APP_ENV` | `development` | Runtime environment (`development`, `testing`, `production`) |
| `APP_DEBUG` | `false` | Enables verbose debug mode when `true` |
| `APP_SECRET_KEY` | Placeholder string | Application cryptographic secret |
| `POSTGRES_DB` | `nexacommerce` | PostgreSQL database name for Docker Compose |
| `POSTGRES_USER` | `nexa_user` | PostgreSQL username |
| `POSTGRES_PASSWORD` | Placeholder string | PostgreSQL password |
| `DATABASE_URL` | `postgresql+psycopg://...` | SQLAlchemy connection URL (PostgreSQL in Docker; local SQLite fallback if unset) |
| `REDIS_URL` | `redis://redis:6379/0` | Redis cache & session state URL |
| `JWT_SECRET_KEY` | Placeholder string | HS256 signing secret for access tokens |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime in minutes |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token & session lifetime in days |
| `FRONTEND_URL` | `http://localhost:5173` | Public storefront origin |
| `BACKEND_URL` | `http://localhost:8000` | Backend API base URL |
| `CORS_ALLOWED_ORIGINS` | Comma-separated URLs | Permitted browser CORS origins |
| `STRIPE_SECRET_KEY` | `sk_test_placeholder...` | Stripe test secret key; uses `MockPaymentAdapter` when placeholder |
| `STRIPE_PUBLISHABLE_KEY` | `pk_test_placeholder...` | Stripe test publishable key |
| `STRIPE_WEBHOOK_SECRET` | `whsec_placeholder...` | Webhook HMAC/Stripe signature verification secret |
| `PAYMENT_CURRENCY` | `USD` | Settlement currency for payment sessions |
| `PAYMENT_SUCCESS_URL` | `.../checkout/success` | Redirect URL after successful checkout |
| `PAYMENT_CANCEL_URL` | `.../checkout/failure` | Redirect URL after canceled/failed checkout |
| `SMTP_HOST` / `SMTP_PORT` | `mailpit` / `1025` | SMTP server hostname and port |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | Empty string | Optional SMTP authentication credentials |
| `EMAIL_FROM` | `no-reply@nexacommerce.local` | Sender address for transactional emails |
| `UPLOAD_DIRECTORY` | `./storage` | Base path for `public/` and `private/` file uploads |
| `MAX_UPLOAD_SIZE` | `10485760` | Maximum allowed upload size in bytes (10 MB) |
| `LOG_LEVEL` | `INFO` | Python logging level |
| `DEFAULT_CURRENCY` | `USD` | Storefront catalog default currency |
| `DEFAULT_TAX_RATE` | `0.08` | Default 8% sales tax rate |

---

## 7. Running Automated Tests

### Backend Test Suite (Pytest + FastAPI TestClient)
```bash
cd nexacommerce/backend
./.venv/bin/pytest -v
```

### Frontend Component Tests & Production Build Check
```bash
cd nexacommerce/frontend
npm test
npm run build
```

---

## 8. Engineering Decisions, Known Limitations & Troubleshooting

- **Stripe Sandbox & Offline Resilience**: When `STRIPE_SECRET_KEY` begins with a real `sk_test_` key (without `placeholder`), `StripePaymentGateway` calls the official `stripe` Python SDK (`stripe.checkout.Session.create`, `stripe.Refund.create`, `stripe.Webhook.construct_event`). When running offline with placeholder keys, it transparently activates the documented `MockPaymentAdapter` with HMAC-SHA256 webhook verification so checkout, webhooks, duplicate-event idempotency, and partial/full refunds work identically offline.
- **Graceful Redis & SMTP Degradation**: `ResilientCacheClient` automatically falls back to a thread-safe in-memory TTL store if Redis is unreachable, and `send_templated_notification` persists every email to the `notifications` table (`delivery_status="logged_local"`) if Mailpit is offline so no business workflow ever crashes due to an offline auxiliary daemon.
- **Troubleshooting**:
  - *Port 8000 or 5173 already in use*: Pass `--port 8001` to Uvicorn or `--port 5174` to Vite and update `VITE_BACKEND_PROXY`.
  - *403 Forbidden on Admin User Edit*: Standard `admin` accounts are intentionally blocked from editing `admin` or `super_admin` users; sign in as `superadmin@nexacommerce.local` for administrator governance.
  - *503 Maintenance Mode*: If `maintenance_mode` was toggled on in Super Admin settings, non-superadmin storefront calls return `503`. Sign in as Super Admin (`/api/v1/auth` and `/api/v1/superadmin` remain accessible) and toggle Maintenance Mode off.

For detailed diagrams, ER schema mappings, and complete REST endpoint specs, see:
- [docs/ARCHITECTURE_AND_WORKFLOWS.md](./docs/ARCHITECTURE_AND_WORKFLOWS.md)
- [docs/DATABASE_ERD.md](./docs/DATABASE_ERD.md)
- [docs/API_AND_RBAC_REFERENCE.md](./docs/API_AND_RBAC_REFERENCE.md)
