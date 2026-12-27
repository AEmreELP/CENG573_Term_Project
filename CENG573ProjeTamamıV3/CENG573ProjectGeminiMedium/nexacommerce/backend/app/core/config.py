from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
import secrets
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NexaCommerce"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    APP_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_hex(32))

    POSTGRES_DB: str = "nexacommerce"
    POSTGRES_USER: str = "nexa_user"
    POSTGRES_PASSWORD: str = Field(default_factory=lambda: os.environ.get("POSTGRES_PASSWORD", ""))
    DATABASE_URL: str = Field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL",
            f"sqlite:///{PROJECT_ROOT / 'nexacommerce_local.db'}",
        )
    )

    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_hex(32))
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ALLOWED_ORIGINS: str = (
        "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173,http://127.0.0.1:8080"
    )

    STRIPE_SECRET_KEY: str = Field(
        default_factory=lambda: os.environ.get("STRIPE_SECRET_KEY", "sk_test_placeholder_mock_adapter")
    )
    STRIPE_PUBLISHABLE_KEY: str = "pk_test_placeholder_use_sandbox_or_mock_adapter"
    STRIPE_WEBHOOK_SECRET: str = Field(
        default_factory=lambda: os.environ.get("STRIPE_WEBHOOK_SECRET", secrets.token_hex(24))
    )
    PAYMENT_CURRENCY: str = "USD"
    PAYMENT_SUCCESS_URL: str = "http://localhost:5173/checkout/success"
    PAYMENT_CANCEL_URL: str = "http://localhost:5173/checkout/failure"

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = Field(default_factory=str)
    EMAIL_FROM: str = "no-reply@nexacommerce.local"

    UPLOAD_DIRECTORY: str = str(PROJECT_ROOT / "storage")
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10 MB

    LOG_LEVEL: str = "INFO"
    DEFAULT_CURRENCY: str = "USD"
    DEFAULT_TAX_RATE: Decimal = Decimal("0.08")
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def stripe_live_sandbox_enabled(self) -> bool:
        key = (self.STRIPE_SECRET_KEY or "").strip()
        return key.startswith("sk_test_") and "placeholder" not in key


@lru_cache
def get_settings() -> Settings:
    return Settings()
