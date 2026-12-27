"""Environment based configuration. Every variable is documented in .env.example."""
from decimal import Decimal
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_MARKERS = ("change-me", "changeme", "replace")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "NexaCommerce"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    APP_SECRET_KEY: str = "change-me-app-secret-key-at-least-32-bytes"
    DATABASE_URL: str = "postgresql+psycopg://nexa:nexa@localhost:5432/nexa"
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str = "change-me-jwt-secret-key-at-least-32-bytes"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    COOKIE_SECURE: bool = False

    FRONTEND_URL: str = "http://localhost:8080"
    BACKEND_URL: str = "http://localhost:8080"
    CORS_ALLOWED_ORIGINS: str = "http://localhost:8080,http://localhost:5173"

    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    PAYMENT_CURRENCY: str = "USD"
    PAYMENT_SUCCESS_URL: str = "http://localhost:8080/payment/success"
    PAYMENT_CANCEL_URL: str = "http://localhost:8080/payment/failure"

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "no-reply@nexacommerce.example"

    UPLOAD_DIRECTORY: str = "./storage"
    MAX_UPLOAD_SIZE: int = 5 * 1024 * 1024
    LOG_LEVEL: str = "INFO"
    DEFAULT_CURRENCY: str = "USD"
    DEFAULT_TAX_RATE: Decimal = Decimal("0.20")

    ORDER_PAYMENT_TIMEOUT_MINUTES: int = 30
    CART_TTL_DAYS: int = 14
    RETURN_WINDOW_DAYS: int = 30
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_LOCK_MINUTES: int = 15
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 30

    @property
    def stripe_enabled(self) -> bool:
        key = self.STRIPE_SECRET_KEY
        return key.startswith(("sk_test_", "rk_test_")) and not any(m in key for m in INSECURE_MARKERS)

    def validate_runtime(self) -> None:
        if self.STRIPE_SECRET_KEY.startswith(("sk_live_", "rk_live_")):
            raise RuntimeError("Live Stripe keys are refused: this application is sandbox-only.")
        if self.APP_ENV == "production":
            for name in ("APP_SECRET_KEY", "JWT_SECRET_KEY"):
                if any(m in getattr(self, name) for m in INSECURE_MARKERS):
                    raise RuntimeError(f"{name} must be changed in production")
            if not self.stripe_enabled:
                raise RuntimeError("The mock payment adapter is disabled in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
