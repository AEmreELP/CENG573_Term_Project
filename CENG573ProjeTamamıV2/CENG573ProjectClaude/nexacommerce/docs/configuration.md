# Configuration and integrations

Copy `.env.example` to `.env`. `scripts/start.sh` does this and generates random secrets.

| Variable | Meaning |
|---|---|
| APP_NAME | Display name used in API and e-mails |
| APP_ENV | `development`, `test` or `production` |
| APP_DEBUG | Verbose debugging; keep `false` |
| APP_SECRET_KEY | Application signing secret, 32+ random characters |
| DATABASE_URL | SQLAlchemy URL (Compose builds its own) |
| POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD | Database created by the Compose postgres service |
| REDIS_URL | Rate limiting and worker wake-up |
| JWT_SECRET_KEY | Access token signing key |
| JWT_ACCESS_TOKEN_EXPIRE_MINUTES | Access token lifetime |
| JWT_REFRESH_TOKEN_EXPIRE_DAYS | Session lifetime |
| FRONTEND_URL | Base of e-mail links and mock checkout |
| BACKEND_URL | Public base URL of the API |
| CORS_ALLOWED_ORIGINS | Comma separated browser origins |
| STRIPE_SECRET_KEY | `sk_test_…` only; empty selects the mock adapter |
| STRIPE_PUBLISHABLE_KEY | `pk_test_…` |
| STRIPE_WEBHOOK_SECRET | `whsec_…` used to verify webhooks |
| PAYMENT_CURRENCY | Currency charged |
| PAYMENT_SUCCESS_URL / PAYMENT_CANCEL_URL | Where the provider returns the customer |
| SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD | Mail server; Mailpit by default |
| EMAIL_FROM | Sender address |
| UPLOAD_DIRECTORY | Where files are stored |
| MAX_UPLOAD_SIZE | Bytes per upload (Nginx allows 6 MB) |
| LOG_LEVEL | `DEBUG`, `INFO`, … |
| DEFAULT_CURRENCY | Display currency |
| DEFAULT_TAX_RATE | Initial tax rate (0.20 = 20%) |
| SEED_DEMO_DATA / DEMO_PASSWORD | Demo data on an empty database |

Optional: ORDER_PAYMENT_TIMEOUT_MINUTES (30), CART_TTL_DAYS (14), RETURN_WINDOW_DAYS (30),
LOGIN_MAX_FAILURES (5), LOGIN_LOCK_MINUTES (15), LOGIN_RATE_LIMIT_PER_MINUTE (30), COOKIE_SECURE (false).

## Stripe test mode

Set the three `STRIPE_*` values to **test** keys, then forward webhooks:

```
stripe listen --forward-to localhost:8080/api/v1/payments/webhook
```

Put the printed `whsec_…` into `.env` and restart the backend. This path has not been run against Stripe.

## Shipping

`app/integrations/shipping.py` defines the provider interface; the shipped implementation is a mock. Prices and the
free threshold are edited under Super admin → Settings.

## Secrets

Secrets come from environment variables. The super admin screen shows them masked and cannot reveal them.
