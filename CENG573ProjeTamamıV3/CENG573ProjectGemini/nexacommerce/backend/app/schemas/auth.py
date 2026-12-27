from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    password_confirmation: str = Field(..., min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=32)
    terms_accepted: bool = Field(...)
    guest_cart_token: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_registration(self) -> RegisterRequest:
        if self.password != self.password_confirmation:
            raise ValueError("Password and password confirmation do not match.")
        if not self.terms_accepted:
            raise ValueError("You must accept the terms and conditions to register.")
        has_letter = any(c.isalpha() for c in self.password)
        has_digit = any(c.isdigit() for c in self.password)
        if not (has_letter and has_digit):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=10)
    guest_cart_token: str | None = Field(default=None, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    reset_token_preview: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=72)
    password_confirmation: str = Field(..., min_length=8, max_length=72)

    @model_validator(mode="after")
    def validate_passwords(self) -> ResetPasswordRequest:
        if self.new_password != self.password_confirmation:
            raise ValueError("New password and confirmation do not match.")
        has_letter = any(c.isalpha() for c in self.new_password)
        has_digit = any(c.isdigit() for c in self.new_password)
        if not (has_letter and has_digit):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=10)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=72)
    password_confirmation: str = Field(..., min_length=8, max_length=72)

    @model_validator(mode="after")
    def validate_passwords(self) -> ChangePasswordRequest:
        if self.new_password != self.password_confirmation:
            raise ValueError("New password and confirmation do not match.")
        if self.current_password == self.new_password:
            raise ValueError("New password must be different from current password.")
        has_letter = any(c.isalpha() for c in self.new_password)
        has_digit = any(c.isdigit() for c in self.new_password)
        if not (has_letter and has_digit):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class TotpSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str


class TotpVerifyRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=8)


class UserSummaryResponse(ORMModel):
    id: int
    email: str
    first_name: str
    last_name: str
    phone: str | None = None
    is_active: bool
    is_verified: bool
    totp_enabled: bool
    last_login_at: datetime | None = None
    avatar_file_id: int | None = None
    roles: list[str] = []
    permissions: list[str] = []
    created_at: datetime


class AuthTokensResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime
    refresh_expires_at: datetime
    session_id: str
    user: UserSummaryResponse
    verification_token_preview: str | None = None


class SessionResponse(ORMModel):
    id: str
    ip_address: str | None = None
    user_agent: str | None = None
    is_active: bool
    is_current: bool = False
    expires_at: datetime
    last_seen_at: datetime
    created_at: datetime
