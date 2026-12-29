"""FastAPI dependency injection helpers for authentication, dual-portal RBAC, and CSRF."""

from collections.abc import Iterable
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_access_token, verify_csrf_tokens
from app.database.session import get_db
from app.models.enums import GOVERNMENT_ROLES, PLATFORM_ADMIN_ROLES, UserRole
from app.models.government_official_assignment import GovernmentOfficialAssignment
from app.models.user import User

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and verify the authenticated active user from a Bearer access JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication required.")

    payload = decode_access_token(credentials.credentials)
    raw_sub = payload.get("sub")
    try:
        user_id = UUID(str(raw_sub))
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Invalid or expired authentication token.")

    return user


def require_roles(allowed_roles: Iterable[UserRole]):
    """Build a FastAPI dependency enforcing membership in an allowed role set."""
    role_set = frozenset(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in role_set:
            raise AuthorizationError("You do not have permission to perform this action.")
        return current_user

    return _checker


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user holds a platform admin role (`admin` or `super_admin`)."""
    if current_user.role not in PLATFORM_ADMIN_ROLES:
        raise AuthorizationError("Administrator privileges are required.")
    return current_user


def require_government_user(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user belongs to the Government Official Portal."""
    if current_user.role not in GOVERNMENT_ROLES:
        raise AuthorizationError("Government portal privileges are required.")
    if current_user.role not in PLATFORM_ADMIN_ROLES and not current_user.official_verified:
        raise AuthorizationError("Government official account is pending verification.")
    return current_user


def require_authority_admin_or_platform(current_user: User = Depends(get_current_user)) -> User:
    """Allow platform admins or verified authority_admin users."""
    allowed = PLATFORM_ADMIN_ROLES | {UserRole.AUTHORITY_ADMIN}
    if current_user.role not in allowed:
        raise AuthorizationError("Authority administrator privileges are required.")
    if current_user.role not in PLATFORM_ADMIN_ROLES and not current_user.official_verified:
        raise AuthorizationError("Government official account is pending verification.")
    return current_user


def get_active_memberships(db: Session, user_id: UUID) -> list[GovernmentOfficialAssignment]:
    """Fetch all active, verified official memberships for a user."""
    stmt = select(GovernmentOfficialAssignment).where(
        GovernmentOfficialAssignment.user_id == user_id,
        GovernmentOfficialAssignment.is_active.is_(True),
        GovernmentOfficialAssignment.is_verified.is_(True),
    )
    return list(db.scalars(stmt).all())


def is_platform_admin(user: User) -> bool:
    """Return True for `admin` (Phase 2 compat) or `super_admin`."""
    return user.role in PLATFORM_ADMIN_ROLES


def has_authority_scope(
    db: Session,
    user: User,
    authority_id: UUID,
    *,
    require_authority_level: bool = False,
) -> bool:
    """Check whether `user` is authorized to act within `authority_id`."""
    if is_platform_admin(user):
        return True
    if user.role not in GOVERNMENT_ROLES or not user.official_verified:
        return False

    memberships = get_active_memberships(db, user.id)
    for m in memberships:
        if m.authority_id != authority_id:
            continue
        if require_authority_level and user.role == UserRole.AUTHORITY_ADMIN:
            return True
        if not require_authority_level:
            return True
    return False


def has_department_scope(
    db: Session,
    user: User,
    authority_id: UUID,
    department_id: UUID | None,
) -> bool:
    """Check whether `user` is authorized for a specific authority + optional department."""
    if is_platform_admin(user):
        return True
    if user.role not in GOVERNMENT_ROLES or not user.official_verified:
        return False

    memberships = get_active_memberships(db, user.id)
    if user.role == UserRole.AUTHORITY_ADMIN:
        return any(m.authority_id == authority_id for m in memberships)

    for m in memberships:
        if m.authority_id != authority_id:
            continue
        # Authority-wide membership (department_id is NULL) covers all departments in the authority.
        if m.department_id is None:
            return True
        if department_id is not None and m.department_id == department_id:
            return True
    return False


def verify_csrf(request: Request) -> None:
    """Validate double-submit CSRF cookie against header on cookie-authenticated mutations."""
    settings = get_settings()
    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(settings.CSRF_HEADER_NAME)
    if not verify_csrf_tokens(csrf_cookie, csrf_header):
        raise AuthorizationError("CSRF token missing or invalid.")
