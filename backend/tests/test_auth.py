"""Authentication, JWT, refresh rotation, CSRF, and revocation tests."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_refresh_token
from app.models import RefreshToken, User, UserRole


def test_register_success_and_never_exposes_password_hash(
    client: TestClient,
    db_session: Session,
) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Riya Sharma",
            "email": "Riya.Sharma@Example.com",
            "password": "StrongPassword123",
            "phone_number": "+919999988888",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == "riya.sharma@example.com"
    assert data["role"] == "citizen"
    assert "hashed_password" not in data
    assert "password" not in data

    stored = db_session.scalar(select(User).where(User.email == "riya.sharma@example.com"))
    assert stored is not None
    assert stored.hashed_password.startswith("$argon2id$")
    assert stored.role == UserRole.CITIZEN


def test_register_duplicate_email_rejected(client: TestClient, citizen_user: User) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another User",
            "email": citizen_user.email.upper(),
            "password": "StrongPassword123",
        },
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


def test_login_success_sets_httponly_cookie_and_hashes_refresh_token(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
) -> None:
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "CitizenPass123"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert "hashed_password" not in body["user"]

    raw_refresh = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_cookie = client.cookies.get(settings.CSRF_COOKIE_NAME)
    assert raw_refresh is not None
    assert csrf_cookie is not None

    set_cookie_headers = resp.headers.get_list("set-cookie")
    refresh_header = next(h for h in set_cookie_headers if h.startswith(f"{settings.REFRESH_COOKIE_NAME}="))
    assert "HttpOnly" in refresh_header
    assert f"Path={settings.REFRESH_COOKIE_PATH}" in refresh_header

    stored_tokens = db_session.scalars(select(RefreshToken)).all()
    assert len(stored_tokens) == 1
    assert stored_tokens[0].token_hash != raw_refresh
    assert stored_tokens[0].token_hash == hash_refresh_token(raw_refresh)


def test_login_failure_returns_generic_error(client: TestClient, citizen_user: User) -> None:
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "WrongPassword999"},
    )
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword999"},
    )
    assert bad_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert bad_pw.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_jwt_authentication_and_me_endpoint(client: TestClient, citizen_user: User) -> None:
    unauth = client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    invalid = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert invalid.status_code == 401

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "CitizenPass123"},
    )
    token = login_resp.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == citizen_user.email
    assert "hashed_password" not in me.json()


def test_refresh_token_rotation_csrf_and_reuse_detection(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
) -> None:
    settings = get_settings()
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "CitizenPass123"},
    )
    assert login_resp.status_code == 200
    old_refresh = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_token = client.cookies.get(settings.CSRF_COOKIE_NAME)
    assert old_refresh and csrf_token

    # Missing CSRF header must be rejected.
    missing_csrf = client.post("/api/v1/auth/refresh")
    assert missing_csrf.status_code == 403

    # Mismatched CSRF header must be rejected.
    bad_csrf = client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: "wrong-csrf"},
    )
    assert bad_csrf.status_code == 403

    # Valid rotation succeeds and issues a new refresh token.
    rotated = client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_token},
    )
    assert rotated.status_code == 200, rotated.text
    new_refresh = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    new_csrf = client.cookies.get(settings.CSRF_COOKIE_NAME)
    assert new_refresh and new_refresh != old_refresh
    assert new_csrf and new_csrf != csrf_token

    old_record = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(old_refresh))
    )
    assert old_record is not None and old_record.revoked_at is not None

    # Replaying the revoked old token must fail and revoke active family tokens.
    client.cookies.set(
        settings.REFRESH_COOKIE_NAME,
        old_refresh,
        path=settings.REFRESH_COOKIE_PATH,
    )
    replay = client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: new_csrf},
    )
    assert replay.status_code == 401

    db_session.expire_all()
    new_record = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(new_refresh))
    )
    assert new_record is not None and new_record.revoked_at is not None


def test_logout_revokes_refresh_token_and_requires_csrf(
    client: TestClient,
    db_session: Session,
    citizen_user: User,
) -> None:
    settings = get_settings()
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": citizen_user.email, "password": "CitizenPass123"},
    )
    assert login_resp.status_code == 200
    raw_refresh = client.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_token = client.cookies.get(settings.CSRF_COOKIE_NAME)
    assert raw_refresh and csrf_token

    no_csrf = client.post("/api/v1/auth/logout")
    assert no_csrf.status_code == 403

    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={settings.CSRF_HEADER_NAME: csrf_token},
    )
    assert logout_resp.status_code == 200

    record = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_refresh))
    )
    assert record is not None and record.revoked_at is not None

    # Attempting to refresh after logout fails.
    client.cookies.set(
        settings.REFRESH_COOKIE_NAME,
        raw_refresh,
        path=settings.REFRESH_COOKIE_PATH,
    )
    client.cookies.set(settings.CSRF_COOKIE_NAME, csrf_token, path="/")
    after_logout = client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_token},
    )
    assert after_logout.status_code == 401
