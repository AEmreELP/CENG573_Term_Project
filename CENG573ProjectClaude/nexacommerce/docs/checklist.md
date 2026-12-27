# Implementation checklist and known limitations

## Completed and verified

| Area | Evidence |
|---|---|
| Schema and migration | `alembic upgrade head` applied; `alembic check` reported no drift |
| Seed data | Ran on an empty PostgreSQL database |
| Authentication, RBAC, shop, coupons, orders, payments, refunds, returns, files | 54 Pytest tests passed |
| Frontend build and component tests | `tsc` + `vite build` succeeded; 4 Vitest tests passed |
| Browser flows through Nginx with the Compose Nginx rules | 13 flows passed in headless Chromium: guest cart, registration, SMTP verification, coupon, failed and successful mock payment, invoice PDF, reload, admin pages, fulfilment, return and refund, product create/edit, support, account and super admin pages, settings, SMTP check, phone-width public pages |
| Compose file syntax | `docker compose config` accepted it |

## Implemented but not verified

- **Docker images and `docker compose up`**: the image registry was blocked where this was built, so no image was
  built or container started. Service health checks, volumes and `scripts/start.sh` are untested.
- **Stripe test mode**: only webhook signature handling was tested with a made-up secret. No call reached Stripe.
- **Mailpit**: SMTP delivery was tested against a local `aiosmtpd` sink instead.
- **TOTP, password reset, CSV import, exports, wishlist, moderation in the browser**: some are covered by API tests
  or only by page loads; they were not all clicked through.
- Accessibility and cross-browser behavior (only Chromium).

## Incomplete or simplified

- Shipping is a mock provider; there is no real carrier.
- Many admin and dashboard endpoints return dictionaries without declared response models, so `api.md` shows
  `object` for them.
- Frontend tests cover shared components only, not pages.
- The UI is English only, and admin tables are basic (no column sorting, IDs shown for some references).
- Variants are edited as text lines in the product form.
- One currency per installation.

## Known limitations

- The Stripe refund call happens inside a database transaction. If the commit fails after Stripe succeeds,
  recovery relies on the webhook.
- Login rate limiting is off while Redis is unavailable (account lockout still works).
- Uploads live on local disk; there is no virus scanning.
- Intended for local evaluation only. Before any public deployment it needs TLS, `COOKIE_SECURE=true`, real
  secret management, backups and a security review.
