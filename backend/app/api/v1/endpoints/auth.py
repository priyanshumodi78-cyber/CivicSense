"""Authentication API endpoints (/api/v1/auth)."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, verify_csrf
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import rate_limit_by_ip
from app.database.session import get_db
from app.models.enums import GOVERNMENT_ROLES
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

_register_rate_limit = rate_limit_by_ip(
    scope="auth_register",
    max_requests_attr="RATE_LIMIT_REGISTER_MAX",
    window_seconds_attr="RATE_LIMIT_REGISTER_WINDOW_SECONDS",
)
_login_rate_limit = rate_limit_by_ip(
    scope="auth_login",
    max_requests_attr="RATE_LIMIT_LOGIN_MAX",
    window_seconds_attr="RATE_LIMIT_LOGIN_WINDOW_SECONDS",
)
_refresh_rate_limit = rate_limit_by_ip(
    scope="auth_refresh",
    max_requests_attr="RATE_LIMIT_REFRESH_MAX",
    window_seconds_attr="RATE_LIMIT_REFRESH_WINDOW_SECONDS",
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new citizen account",
    dependencies=[Depends(_register_rate_limit)],
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a citizen account with an Argon2id password hash."""
    user = auth_service.register_user(db, payload)
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and issue access JWT + refresh cookie",
    dependencies=[Depends(_login_rate_limit)],
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Verify user credentials, return short-lived access JWT, and set auth/CSRF cookies."""
    user = auth_service.authenticate_user(db, payload)
    access_token, expires_in, raw_refresh, csrf_token = auth_service.issue_auth_tokens(db, user)
    auth_service.set_auth_cookies(response, raw_refresh, csrf_token)
    portal = payload.portal or (
        "government" if user.role in GOVERNMENT_ROLES else "citizen"
    )
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        portal=portal,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh cookie and issue a new access JWT",
    dependencies=[Depends(_refresh_rate_limit), Depends(verify_csrf)],
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Rotate the HttpOnly refresh token cookie (requires matching X-CSRF-Token header)."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise AuthenticationError("Invalid or expired refresh token.")

    user, access_token, expires_in, new_raw_refresh, new_csrf = (
        auth_service.rotate_refresh_token(db, raw_refresh)
    )
    auth_service.set_auth_cookies(response, new_raw_refresh, new_csrf)
    portal = "government" if user.role in GOVERNMENT_ROLES else "citizen"
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        portal=portal,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke refresh token and clear authentication cookies",
    dependencies=[Depends(verify_csrf)],
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the current refresh token (requires matching X-CSRF-Token header) and clear cookies."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    auth_service.revoke_refresh_token(db, raw_refresh)
    auth_service.clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return profile details for the currently authenticated user."""
    return UserResponse.model_validate(current_user)
