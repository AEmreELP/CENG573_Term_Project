# Workflows and business rules

## Authentication

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  B->>A: POST /auth/register
  A-->>B: account created, verification e-mail queued
  B->>A: POST /auth/verify-email {token}
  B->>A: POST /auth/login (+ otp if enabled)
  A-->>B: access token + refresh cookie
  B->>A: request with expired token
  A-->>B: 401 invalid_token
  B->>A: POST /auth/refresh (cookie)
  A-->>B: new access token + rotated cookie
```

- Passwords: at least 10 characters with upper case, lower case and a digit; hashed with Argon2.
- 5 failed logins lock the account for 15 minutes; logins are also rate limited per IP (needs Redis).
- E-mail verification is required to place an order. Reset and verification links are single use.

## Pricing

1. Unit price = discount price (or regular price) + variant delta, then the best active promotion (not stacked).
2. A coupon applies to eligible lines only, capped by its maximum discount and the eligible subtotal.
3. The discount is split across eligible lines in proportion; the last line absorbs the rounding cent.
4. Tax is per line on the discounted amount (product rate, else the store default). Shipping is not taxed.
5. Standard shipping is free above the configured threshold.

Coupons can be limited by dates, minimum order, total uses, uses per customer, products and categories.

## Orders

```mermaid
stateDiagram-v2
  [*] --> pending_payment
  pending_payment --> paid
  pending_payment --> canceled: canceled or expired
  paid --> processing
  processing --> shipped
  shipped --> delivered
  paid --> canceled: refund + restock
  processing --> canceled: refund + restock
  delivered --> return_requested
  return_requested --> returned
  return_requested --> delivered: rejected
  returned --> refunded
  returned --> partially_refunded
  delivered --> partially_refunded
  delivered --> refunded
  canceled --> refunded
```

- Placing an order reserves stock and records coupon use in one transaction.
- The same idempotency key always returns the same order.
- Unpaid orders expire after 30 minutes and release stock and coupon use.
- Customers may cancel until the order ships.

## Payment

```mermaid
sequenceDiagram
  participant C as Customer
  participant A as API
  participant G as Gateway (Stripe test / mock)
  C->>A: POST /payments/checkout
  A->>G: create session
  A-->>C: checkout URL
  C->>G: pay
  G->>A: signed webhook
  A->>A: record event once, lock order then payment
  A->>A: paid: commit stock, invoice, e-mails
```

- A payment is only marked successful by a verified provider event (or the mock endpoint outside production).
- Events are unique per provider and event id, and out-of-order events never move a payment backwards.
- A failed attempt reuses the same provider session.
- No card numbers or security codes ever reach this application.

## Returns and refunds

```mermaid
stateDiagram-v2
  [*] --> requested
  requested --> approved
  requested --> rejected
  approved --> received: inspection, optional restock
  received --> refunded
```

- Only delivered orders, within 30 days, and only quantities not already returned or pending.
- Refund = the paid line total (after discount, with tax) pro rata. Shipping is not refunded by returns.
- Staff can also refund any amount up to what is left on the payment.
- A full refund of an order that never shipped puts the stock back.

## Files

Types are checked by content. Images are re-encoded. Names are random. Only product images are public;
other files are served to their owner or to staff with the matching permission.

## Notifications

Events are written to the `notifications` table and sent by the worker with retries. Bodies containing one-time
links are erased after delivery. Customers can turn off login, order and support messages.
