# NexaCommerce — Full-Stack E-Commerce & Operations Management Platform

NexaCommerce is a complete, database-driven commercial e-commerce storefront, customer portal, operations administration console, and super-administration governance platform engineered with **React + TypeScript + Tailwind CSS** and **Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL + Redis + Nginx + Mailpit**.

> **Environment & Credential Notice**: NexaCommerce is configured exclusively for isolated local development and academic software evaluation using synthetic customer profiles, sandbox/mock payment credentials, and local Mailpit SMTP capture. Never use demonstration credentials in a production deployment.

---

## 1. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript 5, Vite 5, React Router 6, Axios (with JWT refresh interceptor), Tailwind CSS 3, Lucide Icons, Vitest + React Testing Library |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.0 ORM, Pydantic v2 & `pydantic-settings`, Alembic Migrations, Uvicorn, `bcrypt`, `PyJWT`, `pyotp` (RFC 6238 TOTP), `reportlab` (PDF Invoices), `Jinja2` (HTML Email Templates), `Pillow` |
| **Data & Cache** | PostgreSQL 16 (50 relational tables, fixed-point `NUMERIC(12, 2)` monetary types), Redis 7 (catalog cache & transient checkout state with resilient in-memory fallback) |
| **Infrastructure** | Docker, Docker Compose, Nginx 1.27 Reverse Proxy, Mailpit Local SMTP Server & Web UI |
| **Integrations** | Official `stripe` Python SDK (test mode) + deterministic `MockSandboxPaymentAdapter`, SMTP Email Integration, Configurable Shipping Carrier & Tracking Abstraction |

---

## 2. Project Directory Structure

```text
nexacommerce/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py                 # JWT session auth, RBAC permissions, ownership checks
│   │   │   └── v1/                     # Versioned REST routers (auth, users, products, cart, orders, payments, reviews, files, support, admin, superadmin, system)
│   │   ├── core/                       # Settings, database engine, exceptions, logging, Redis cache, RBAC catalog, security
│   │   ├── integrations/               # Stripe SDK / sandbox adapter, SMTP Mailpit adapter, mock shipping & tracking service
│   │   ├── middleware/                 # Request-ID tracing, latency headers, maintenance-mode write guard
│   │   ├── models/                     # 50 SQLAlchemy 2.0 relational tables across IAM, Customer, Catalog, Shopping, Orders, Finance, Admin
│   │   ├── schemas/                    # Pydantic v2 request/response validation contracts
│   │   ├── services/                   # Transactional domain services & reporting engines
│   │   ├── tasks/                      # Expired cart, session, stock reservation cleanup & email retry tasks
│   │   ├── utils/                      # ReportLab PDF tax invoice generator
│   │   └── main.py                     # FastAPI application factory & OpenAPI configuration
│   ├── alembic/                        # Alembic environment & initial 50-table schema migration
│   ├── scripts/
│   │   ├── entrypoint.sh               # Container migration, deterministic seeding & Uvicorn startup
│   │   └── seed_data.py                # Deterministic synthetic seed generator
│   ├── tests/                          # 7-suite Pytest functional, financial, security & concurrency tests
│   ├── alembic.ini
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/client.ts               # Axios instance with Bearer auth, guest cart token & 401 token refresh
│   │   ├── components/                 # Native <dialog> Modal, Navbar, Footer, ProductCard, DataTable, SalesChart, SharedUI
│   │   ├── contexts/                   # AuthContext, CartContext, ToastContext
│   │   ├── layouts/                    # Responsive StorefrontLayout
│   │   ├── pages/
│   │   │   ├── public/                 # Home, Catalog/Search/Category, ProductDetail, Cart, Multi-Step Checkout, Auth, Static pages
│   │   │   ├── account/                # 11-tab Customer Account Dashboard
│   │   │   ├── admin/                  # 13-module Store Administration Console
│   │   │   └── superadmin/             # 8-module Root Governance & RBAC SuperAdmin Console
│   │   ├── test/                       # Vitest + Testing Library component suite
│   │   └── types/                      # Shared TypeScript domain interfaces
│   ├── nginx.spa.conf
│   ├── package.json
│   └── Dockerfile
├── infrastructure/
│   └── nginx/nginx.conf                # Reverse proxy routing /, /api/, /docs, and /storage/public/
├── storage/                            # Separated public/products and private/* local file storage
├── scripts/
│   ├── start_docker.sh                 # One-command local Docker Compose launcher
│   ├── sample_products_import.csv      # Synthetic CSV product import sample
│   └── sample_inventory_import.csv     # Synthetic CSV inventory import sample
├── docs/
│   ├── ARCHITECTURE_AND_DATABASE.md    # Modular architecture & Mermaid 50-table ER diagram
│   ├── WORKFLOWS_AND_BUSINESS_RULES.md # RBAC permission matrix, Mermaid state/sequence diagrams & business rules
│   ├── API_REFERENCE.md                # Complete /api/v1 endpoint inventory (105 paths, 128 operations)
│   └── OPERATIONS_AND_CHECKLIST.md     # Configuration variables, troubleshooting & acceptance checklist
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## 3. Quick Start — Docker Compose Deployment (Recommended)

Docker Compose starts `postgres`, `redis`, `mailpit`, `backend` (auto-running `alembic upgrade head` and `scripts/seed_data.py`), `frontend`, and `nginx` bound strictly to `127.0.0.1` for local-only evaluation:

```bash
cd nexacommerce
cp .env.example .env
docker compose up --build -d
```

Once healthy:
- **Storefront, Customer Portal, Admin & SuperAdmin Dashboards**: http://localhost:8080
- **Interactive Swagger UI / OpenAPI 3.1**: http://localhost:8080/docs
- **Health & Readiness Endpoints**: http://localhost:8080/api/v1/health and http://localhost:8080/api/v1/ready
- **Mailpit Transactional Email Inbox**: http://localhost:8025

To view logs or stop the stack:
```bash
docker compose logs -f backend
docker compose down
```

---

## 4. Local Development Execution (Without Docker)

### 4.1 Backend (Python 3.12)
```bash
cd nexacommerce/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Point DATABASE_URL to your local PostgreSQL database (or sqlite:///./local_dev.db for quick offline testing)
alembic upgrade head
python scripts/seed_data.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 4.2 Frontend (Node + Vite)
```bash
cd nexacommerce/frontend
npm install
npm run dev
```
Open http://localhost:5173 (Vite proxies `/api` and `/storage/public` automatically to `http://localhost:8000`).

---

## 5. Synthetic Demonstration Accounts & Sample Data

Running `python scripts/seed_data.py` idempotently initializes:
- **5 Categories**, **50 Products** (with locally rendered PNG product artwork), **24 Product Variants**, **32 Customer Reviews**
- **20 Historical Orders**, **18 Payment Records & Transactions**, **5 Coupons** (`WELCOME10`, `SAVE25`, `TECH15`, `VIP50`, `EXPIRED20`), **5 Return Requests**, **10 Support Tickets**

| Role | Email Address (Synthetic Demo) | Password (Demo Only) | Capabilities |
| :--- | :--- | :--- | :--- |
| **Super Administrator** | `superadmin@nexacommerce.demo` | `DemoSuperAdmin123!` | Full governance: manage admins, RBAC roles & permissions, masked settings, integrations, feature flags, maintenance mode, global session revocation, system audit logs |
| **Administrator (Ops)** | `admin.ops@nexacommerce.demo` | `DemoAdmin123!` | Products, categories, inventory, CSV import/export, order shipping, returns inspection, authorized refunds, coupons, review moderation, support desk, sales reports |
| **Administrator (Catalog)** | `admin.catalog@nexacommerce.demo` | `DemoAdmin123!` | Store catalog, inventory, orders, and operational logs |
| **Customers (1–10)** | `customer1@nexacommerce.demo` … `customer10@nexacommerce.demo` | `DemoCustomer123!` | Shopping cart, coupons, multi-step checkout, sandbox payments, PDF invoices, order cancellation, returns, reviews, wishlists, support tickets, TOTP 2FA |

---

## 6. Running Automated Tests

### Backend Test Suite (Pytest)
Covers Authentication, RBAC Authorization & Ownership, Catalog & Staff SKU Search, Guest Cart Migration & Checkout Totals, Stripe/Sandbox Payments & Idempotent Webhooks, Refunds, Concurrent Inventory Conflicts, File Upload Validation, CSV Import/Export, and Seeded System Verification:

```bash
cd nexacommerce/backend
./.venv/bin/pytest tests -v
```

### Frontend Typecheck, Production Build & Component Tests (Vitest)
```bash
cd nexacommerce/frontend
npm run build
npm test
```

---

## 7. Detailed Documentation Index

- [Architecture & 50-Table ER Diagram](docs/ARCHITECTURE_AND_DATABASE.md)
- [Workflows, RBAC Matrix & Business Rules](docs/WORKFLOWS_AND_BUSINESS_RULES.md)
- [REST API Endpoint Reference (`/api/v1`)](docs/API_REFERENCE.md)
- [Configuration, Troubleshooting & Verification Checklist](docs/OPERATIONS_AND_CHECKLIST.md)
