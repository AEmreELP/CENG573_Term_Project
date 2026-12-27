from datetime import datetime

from sqlalchemy import Column, ForeignKey, String, Table, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Model, fk

user_roles = Table(
    "user_roles", Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True, index=True),
)
role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Permission(Model):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")


class Role(Model):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")
    is_system: Mapped[bool] = mapped_column(default=False)
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")


class User(Model):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(default=True)
    email_verified_at: Mapped[datetime | None]
    terms_accepted_at: Mapped[datetime | None]
    locked_until: Mapped[datetime | None]
    failed_logins: Mapped[int] = mapped_column(default=0)
    last_login_at: Mapped[datetime | None]
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    totp_enabled: Mapped[bool] = mapped_column(default=False)
    totp_last_step: Mapped[int | None]
    roles: Mapped[list[Role]] = relationship(secondary=user_roles, lazy="selectin")

    @property
    def role_names(self) -> set[str]:
        return {r.name for r in self.roles}

    @property
    def permission_codes(self) -> set[str]:
        return {p.code for r in self.roles for p in r.permissions}

    @property
    def is_staff(self) -> bool:
        return bool(self.role_names - {"customer"})


class UserSession(Model):
    __tablename__ = "user_sessions"
    public_id: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    last_seen_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None]


class RefreshToken(Model):
    __tablename__ = "refresh_tokens"
    session_id: Mapped[int] = fk("user_sessions.id", ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class PasswordResetToken(Model):
    __tablename__ = "password_reset_tokens"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class EmailVerificationToken(Model):
    __tablename__ = "email_verification_tokens"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class LoginAttempt(Model):
    __tablename__ = "login_attempts"
    email: Mapped[str] = mapped_column(String(255), index=True)
    user_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    success: Mapped[bool]
    reason: Mapped[str | None] = mapped_column(String(64))


class CustomerProfile(Model):
    __tablename__ = "customer_profiles"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    avatar_file_id: Mapped[int | None] = fk("uploaded_files.id", ondelete="SET NULL", nullable=True)
    bio: Mapped[str | None] = mapped_column(String(500))
    admin_note: Mapped[str | None] = mapped_column(String(500))
    __table_args__ = (UniqueConstraint("user_id"),)


class Address(Model):
    __tablename__ = "addresses"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(16))  # shipping | billing
    full_name: Mapped[str] = mapped_column(String(160))
    line1: Mapped[str] = mapped_column(String(200))
    line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str] = mapped_column(String(24))
    country: Mapped[str] = mapped_column(String(2))
    phone: Mapped[str | None] = mapped_column(String(32))
    is_default: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime | None]


class NotificationPreference(Model):
    __tablename__ = "notification_preferences"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    login_alerts: Mapped[bool] = mapped_column(default=False)
    order_updates: Mapped[bool] = mapped_column(default=True)
    support_updates: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (UniqueConstraint("user_id"),)
