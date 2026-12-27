# NexaCommerce — System Architecture & Workflow Diagrams

## 1. Modular Monolithic Architecture

NexaCommerce implements a modular monolithic architecture separating presentation portals, versioned REST routers, transactional domain services, relational persistence, and external integration adapters.

```mermaid
flowchart TD
    subgraph Client["Frontend SPA (React + TypeScript + Tailwind)"]
        Storefront["Public Storefront (17 Pages)"]
        CustPortal["Customer Account Portal"]
        AdminUI["Administration Dashboard"]
        SuperUI["Super Administration Console"]
    end

    Nginx["Nginx Reverse Proxy (:8080)"]
    Client --> Nginx

    subgraph Backend["FastAPI Modular Monolith (/api/v1)"]
        MW["RequestContextMiddleware (X-Request-ID, Upload Guard, Maintenance Mode)"]
        Routers["Versioned API Routers (Auth, Users, Products, Cart, Orders, Payments, Files, Support, Admin, Superadmin)"]
        RBAC["Authorization Layer (JWT + Session Check + Role & Permission Guards)"]
        Services["Domain Services (Auth, Catalog, Cart/Coupon, Order/Inventory, Payment/Refund, File/CSV, Audit)"]
        Tasks["Maintenance Tasks (Session, Cart, Reservation & Notification Cleanup)"]
    end

    Nginx --> MW --> Routers --> RBAC --> Services

    subgraph DataAndInfra["Persistence & External Integrations"]
        PG[("PostgreSQL 16 (49 Tables + Alembic)")]
        Redis[("Redis 7 Cache (In-Memory Fallback)")]
        FS[("Local Storage (public/products & private/*)")]
        Stripe["Stripe SDK Test Mode / MockPaymentAdapter"]
        Mailpit["Mailpit SMTP (:1025 / :8025)"]
        Shipping["Configurable Shipping & Tracking Service"]
    end

    Services --> PG
    Services --> Redis
    Services --> FS
    Services --> Stripe
    Services --> Mailpit
    Services --> Shipping
    Tasks --> PG
```

---

## 2. Authentication & Token Rotation Workflow

```mermaid
sequenceDiagram
    participant U as Browser Client
    participant A as FastAPI /api/v1/auth
    participant DB as PostgreSQL (IAM Tables)
    participant M as Mailpit SMTP

    U->>A: POST /auth/register (first_name, last_name, email, password, terms)
    A->>DB: Insert User (bcrypt hash), Role=customer, Profile, Wishlist, EmailVerificationToken
    A->>DB: Create UserSession + SHA-256 hashed RefreshToken
    A->>M: Send registration & verification token email
    A-->>U: 201 Created (JWT access_token + opaque refresh_token)

    U->>A: POST /auth/login (+ optional TOTP & guest_cart_token)
    A->>DB: Record LoginAttempt, check lockout threshold, merge guest cart
    A-->>U: 200 OK (access_token + refresh_token)

    U->>A: POST /auth/refresh (refresh_token)
    A->>DB: Verify unrevoked hash & active UserSession, rotate RefreshToken
    A-->>U: 200 OK (new access_token + rotated refresh_token)
```

---

## 3. Order Lifecycle & Inventory Reservation State Machine

```mermaid
stateDiagram-v2
    [*] --> pending_payment: POST /orders (Atomic Stock Reserved)
    pending_payment --> paid: Payment Confirmed / Webhook (Reserved -> Sold)
    pending_payment --> canceled: Customer Cancel or Reservation Expired (Stock Released)
    paid --> processing: Admin Fulfillment Start (Shipment Created)
    paid --> canceled: Cancel Before Dispatch (Stock Restored)
    paid --> partially_refunded: Partial Refund Issued
    paid --> refunded: Full Refund Issued
    processing --> shipped: Dispatched With Tracking Number
    processing --> canceled: Pre-Carrier Cancel (Stock Restored)
    shipped --> delivered: Carrier Delivery Confirmed
    shipped --> return_requested: Customer Submits Return
    delivered --> return_requested: Customer Submits Return
    return_requested --> returned: Admin Approves Return (Stock Restocked)
    return_requested --> delivered: Admin Rejects Return
    returned --> partially_refunded: Partial Refund Processed
    returned --> refunded: Full Refund Processed
    partially_refunded --> refunded: Remaining Balance Refunded
```

---

## 4. Sandbox Payment, Webhook Idempotency & Refund Workflow

```mermaid
sequenceDiagram
    participant C as Customer / Admin
    participant P as PaymentService
    participant S as Stripe SDK / MockAdapter
    participant DB as PostgreSQL (Orders & Finance)

    C->>P: POST /api/v1/payments/checkout (order_id)
    P->>S: create_checkout_session(order_ref, amount, currency)
    S-->>P: session_id, payment_intent_id, checkout_url
    P->>DB: Insert Payment(status=pending) + PaymentTransaction
    P-->>C: 201 Created (Payment details)

    S->>P: POST /api/v1/payments/webhook (Stripe-Signature HMAC)
    P->>P: Verify signature & check PaymentEvent.external_event_id
    alt Duplicate external_event_id
        P-->>S: 200 OK (duplicate=true, idempotent no-op)
    else New checkout.session.completed event
        P->>DB: Record PaymentEvent, Payment->succeeded, Order->paid, Reserved->Sold
        P-->>S: 200 OK (processed)
    end

    C->>P: POST /api/v1/admin/refunds (order_id, amount, reason)
    P->>P: Validate amount <= (payment.amount - payment.refunded_amount)
    P->>S: create_refund(payment_intent_id, amount)
    P->>DB: Insert Refund + RefundTransaction, update Payment & Order status
    P-->>C: 201 Created (RefundOut)
```
