"""Cryptographic, JWT, opaque refresh token, and CSRF utilities.

Never log raw passwords, JWTs, refresh tokens, CSRF secrets, or signing keys.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

# Argon2id is the default type in argon2-cffi PasswordHasher.
_password_hasher = PasswordHasher()


def _get_jwt_secret() -> str:
    """Return the configured JWT secret key or fail fast if unset."""
    secret = get_settings().JWT_SECRET_KEY
    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured. Set a strong random secret in backend/.env."
        )
    return secret


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(hashed_password: str) -> bool:
    """Return True if an Argon2 hash should be upgraded with current parameters."""
    return _password_hasher.check_needs_rehash(hashed_password)


def create_access_token(*, user_id: UUID, role: str) -> tuple[str, int]:
    """Create a short-lived signed JWT access token.

    Returns a tuple of (encoded_jwt, expires_in_seconds).
    """
    settings = get_settings()
    secret = _get_jwt_secret()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = now + expires_delta

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "jti": secrets.token_hex(16),
    }
    token = jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an access JWT, raising generic AuthenticationError."""
    settings = get_settings()
    secret = _get_jwt_secret()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type", "role"]},
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid or expired authentication token.")

    return payload


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token (raw value only sent via HttpOnly cookie)."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a refresh token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a random token for the CSRF double-submit cookie."""
    return secrets.token_urlsafe(32)


def verify_csrf_tokens(cookie_token: str | None, header_token: str | None) -> bool:
    """Compare CSRF cookie and header values in constant time."""
    if not cookie_token or not header_token:
        return False
    return secrets.compare_digest(cookie_token, header_token)
