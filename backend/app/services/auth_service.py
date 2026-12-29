"""Authentication, refresh token rotation, and cookie management service."""

from datetime import datetime, timedelta, timezone

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.models.enums import GOVERNMENT_ROLES, UserRole
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Register a new citizen account with an Argon2id password hash."""
    existing = db.scalar(select(User.id).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError("An account with this email address already exists.")

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        phone_number=payload.phone_number,
        role=UserRole.CITIZEN,
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An account with this email address already exists.") from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: LoginRequest) -> User:
    """Authenticate credentials using generic errors to prevent account enumeration."""
    generic_error = AuthenticationError("Invalid email or password.")
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None:
        raise generic_error

    if not verify_password(payload.password, user.hashed_password):
        raise generic_error

    if not user.is_active:
        raise generic_error

    # Role-aware portal enforcement (keeps generic error to prevent enumeration).
    if payload.portal == "government":
        if user.role not in GOVERNMENT_ROLES:
            raise generic_error
        if user.role not in {UserRole.ADMIN, UserRole.SUPER_ADMIN} and not user.official_verified:
            raise generic_error
    elif payload.portal == "citizen":
        if user.role != UserRole.CITIZEN:
            raise generic_error

    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)
        db.commit()
        db.refresh(user)

    return user


def issue_auth_tokens(db: Session, user: User) -> tuple[str, int, str, str]:
    """Create access JWT, persist hashed refresh token, and generate CSRF token.

    Returns (access_token, expires_in_seconds, raw_refresh_token, csrf_token).
    """
    settings = get_settings()
    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    raw_refresh = generate_refresh_token()
    csrf_token = generate_csrf_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=expires_at,
    )
    db.add(refresh_record)
    db.commit()

    return access_token, expires_in, raw_refresh, csrf_token


def rotate_refresh_token(db: Session, raw_refresh_token: str) -> tuple[User, str, int, str, str]:
    """Validate, revoke old refresh token, and issue rotated replacement tokens.

    If a revoked token is presented, all active tokens for that user are revoked
    as a token-reuse mitigation.
    """
    settings = get_settings()
    invalid_exc = AuthenticationError("Invalid or expired refresh token.")
    token_hash = hash_refresh_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    record = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    if record is None:
        raise invalid_exc

    if record.revoked_at is not None:
        # Possible token replay: revoke remaining active refresh tokens for this user.
        active_tokens = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == record.user_id,
                RefreshToken.revoked_at.is_(None),
            )
        ).all()
        for active in active_tokens:
            active.revoked_at = now
        db.commit()
        raise invalid_exc

    if record.expires_at <= now:
        record.revoked_at = now
        db.commit()
        raise invalid_exc

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        record.revoked_at = now
        db.commit()
        raise invalid_exc

    # Revoke old token and create replacement atomically in one transaction.
    record.revoked_at = now

    new_raw_refresh = generate_refresh_token()
    new_csrf_token = generate_csrf_token()
    new_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(new_raw_refresh),
            expires_at=new_expires_at,
        )
    )
    db.commit()

    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    return user, access_token, expires_in, new_raw_refresh, new_csrf_token


def revoke_refresh_token(db: Session, raw_refresh_token: str | None) -> None:
    """Revoke the provided refresh token if it exists and is not yet revoked."""
    if not raw_refresh_token:
        return
    token_hash = hash_refresh_token(raw_refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(timezone.utc)
        db.commit()


def set_auth_cookies(response: Response, raw_refresh_token: str, csrf_token: str) -> None:
    """Attach HttpOnly refresh token cookie and readable CSRF double-submit cookie."""
    settings = get_settings()
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    """Remove refresh and CSRF cookies using matching scope attributes."""
    settings = get_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )
