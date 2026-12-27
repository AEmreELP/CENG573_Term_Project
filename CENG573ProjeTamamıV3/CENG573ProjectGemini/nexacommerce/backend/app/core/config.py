from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core Application
    APP_NAME: str = "NexaCommerce"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_SECRET_KEY: str = "nexacommerce-local-dev-secret-key-min-32-bytes"
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    # Database & Redis
    POSTGRES_DB: str = "nexacommerce"
    POSTGRES_USER: str = "nexacommerce_user"
    POSTGRES_PASSWORD: str = "nexacommerce_dev_password"
    DATABASE_URL: str = "postgresql+psycopg://nexacommerce_user:nexacommerce_dev_password@localhost:5432/nexacommerce"
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT & Authentication
    JWT_SECRET_KEY: str = "nexacommerce-local-jwt-secret-key-min-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 15
    EXPOSE_TOKEN_PREVIEW: bool = False

    # URLs & CORS
    FRONTEND_URL: str = "http://localhost:8080"
    BACKEND_URL: str = "http://localhost:8080/api/v1"
    CORS_ALLOWED_ORIGINS: str = "http://localhost:8080,http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Stripe / Sandbox Payment
    PAYMENT_PROVIDER_MODE: str = "mock"
    STRIPE_SECRET_KEY: str = "sk_test_placeholder_do_not_use_live_keys"
    STRIPE_PUBLISHABLE_KEY: str = "pk_test_placeholder_do_not_use_live_keys"
    STRIPE_WEBHOOK_SECRET: str = "whsec_placeholder_webhook_signing_secret"
    PAYMENT_CURRENCY: str = "USD"
    PAYMENT_SUCCESS_URL: str = "http://localhost:8080/checkout/success"
    PAYMENT_CANCEL_URL: str = "http://localhost:8080/checkout/failure"

    # Commerce Defaults
    DEFAULT_CURRENCY: str = "USD"
    DEFAULT_TAX_RATE: Decimal = Decimal("0.08")
    FREE_SHIPPING_THRESHOLD: Decimal = Decimal("100.00")
    STANDARD_SHIPPING_RATE: Decimal = Decimal("9.99")
    EXPRESS_SHIPPING_RATE: Decimal = Decimal("24.99")
    RESERVATION_TTL_MINUTES: int = 30
    LOW_STOCK_THRESHOLD: int = 10

    # SMTP / Mailpit
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = False
    EMAIL_FROM: str = "noreply@nexacommerce.local"
    EMAIL_ENABLED: bool = True

    # File Storage
    UPLOAD_DIRECTORY: str = str(BASE_DIR / "storage")
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10 MB

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ALLOWED_ORIGINS.split(",") if origin.strip()]

    @field_validator("DEFAULT_CURRENCY", "PAYMENT_CURRENCY")
    @classmethod
    def uppercase_currency(cls, v: str) -> str:
        return v.strip().upper()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
