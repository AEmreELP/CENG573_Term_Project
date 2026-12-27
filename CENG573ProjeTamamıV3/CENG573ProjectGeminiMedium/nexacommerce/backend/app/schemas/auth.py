from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator
from app.schemas.common import APIModel, ValidEmailStr


class RegisterRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: ValidEmailStr
    password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    terms_accepted: bool

    @model_validator(mode="after")
    def validate_registration(self):
        if self.password != self.password_confirmation:
            raise ValueError("Password and password confirmation do not match.")
        if not self.terms_accepted:
            raise ValueError("You must accept the terms and conditions to register.")
        if not any(c.isalpha() for c in self.password) or not any(c.isdigit() for c in self.password):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class LoginRequest(BaseModel):
    email: ValidEmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: Optional[str] = Field(default=None, max_length=12)
    guest_cart_token: Optional[str] = Field(default=None, max_length=120)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class ForgotPasswordRequest(BaseModel):
    email: ValidEmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_reset(self):
        if self.new_password != self.password_confirmation:
            raise ValueError("New password and password confirmation do not match.")
        if not any(c.isalpha() for c in self.new_password) or not any(c.isdigit() for c in self.new_password):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_change(self):
        if self.new_password != self.password_confirmation:
            raise ValueError("New password and password confirmation do not match.")
        if self.current_password == self.new_password:
            raise ValueError("New password must be different from current password.")
        if not any(c.isalpha() for c in self.new_password) or not any(c.isdigit() for c in self.new_password):
            raise ValueError("Password must contain at least one letter and one number.")
        return self


class TOTPVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class TOTPDisableRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=8)


class TOTPSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class UserSummaryOut(APIModel):
    id: int
    email: str
    first_name: str
    last_name: str
    phone_number: Optional[str] = None
    is_active: bool
    is_verified: bool
    is_locked: bool
    totp_enabled: bool
    avatar_file_id: Optional[int] = None
    roles: list[str]
    permissions: list[str]
    last_login_at: Optional[datetime] = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = Field(default_factory=lambda: "bearer")
    expires_in: int
    session_id: int
    user: UserSummaryOut


class PasswordResetRequestOut(BaseModel):
    message: str


class SessionOut(APIModel):
    id: int
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    is_active: bool
    is_current: bool = False
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    last_seen_at: datetime
    created_at: datetime
