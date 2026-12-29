"""Phase 1 backend configuration, database scaffold, and health tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, Session

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.database import session as db_session
from app.main import app


@pytest.fixture(autouse=True)
def reset_db_and_settings(monkeypatch: pytest.MonkeyPatch):
    """Reset cached settings and SQLAlchemy globals around each test."""
    get_settings.cache_clear()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    db_session._engine = None
    db_session._session_factory = None
    yield
    if db_session._engine is not None:
        db_session._engine.dispose()
    db_session._engine = None
    db_session._session_factory = None
    get_settings.cache_clear()


def test_settings_loads_env_example_and_normalizes_blanks() -> None:
    env_example = Path(BACKEND_DIR) / ".env.example"
    settings = Settings(_env_file=env_example)

    assert settings.APP_NAME == "CivicSense API"
    assert settings.CORS_ORIGINS == ["http://localhost:5173"]
    assert settings.ML_ENABLED is True
    assert settings.ML_DEV_BASELINE_ENABLED is True
    assert settings.ML_MODEL_PATH is None
    assert settings.ML_MODEL_VERSION is None


def test_settings_rejects_wildcard_cors_with_credentials() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(_env_file=None, CORS_ORIGINS=["*"])


def test_settings_requires_secure_cookie_for_samesite_none() -> None:
    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        Settings(
            _env_file=None,
            REFRESH_COOKIE_SAMESITE="none",
            REFRESH_COOKIE_SECURE=False,
        )


def test_missing_or_blank_database_url_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(_env_file=None, DATABASE_URL=None),
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        db_session.get_engine()

    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(_env_file=None, DATABASE_URL="   "),
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        db_session.get_engine()


def test_engine_initializes_for_postgresql_psycopg_dialect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test_user:test_pass@localhost:5432/test_db",
    )
    engine = db_session.get_engine()
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"


def test_db_session_lifecycle_and_close_on_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    assert issubclass(db_session.Base, DeclarativeBase)

    gen = db_session.get_db()
    sess = next(gen)
    assert isinstance(sess, Session)
    assert sess.execute(text("SELECT 1")).scalar_one() == 1

    closed = False
    original_close = sess.close

    def tracked_close() -> None:
        nonlocal closed
        closed = True
        original_close()

    sess.close = tracked_close  # type: ignore[method-assign]
    with pytest.raises(ValueError, match="boom"):
        gen.throw(ValueError("boom"))
    assert closed is True


def test_health_endpoint_and_cors_headers() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    allowed = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type, X-CSRF-Token",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed.headers.get("access-control-allow-credentials") == "true"
    assert "X-CSRF-Token" in allowed.headers.get("access-control-allow-headers", "")

    disallowed = client.options(
        "/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.status_code == 400
    assert disallowed.headers.get("access-control-allow-origin") is None
