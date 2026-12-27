import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from cryptography.fernet import Fernet

from app.core.config import settings

_hasher = PasswordHasher()


def now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Opaque tokens are stored only as keyed hashes."""
    return hmac.new(settings.APP_SECRET_KEY.encode(), token.encode(), hashlib.sha256).hexdigest()


def create_access_token(user_id: int, session_id: str) -> str:
    issued = now()
    payload = {"sub": str(user_id), "sid": session_id, "type": "access", "iat": issued,
               "exp": issued + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"],
                             options={"require": ["exp", "sub", "sid"]})
    except jwt.PyJWTError:
        return None
    return payload if payload.get("type") == "access" else None


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(settings.APP_SECRET_KEY.encode()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()
