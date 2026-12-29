"""Shared pytest fixtures backed by an isolated PostgreSQL + PostGIS test database."""

from collections.abc import Generator
import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, get_settings
from app.core.rate_limit import rate_limiter, redis_rate_limiter
from app.core.security import hash_password
from app.database.session import get_db
from app.main import app
from app.models.enums import UserRole
from app.models.issue_category import IssueCategory
from app.models.user import User

DEFAULT_TEST_DB_NAME = "civicsense_test_db"
TEST_JWT_SECRET = "test-only-secret-key-never-use-in-production-0123456789abcdef"


def _resolve_test_database_url() -> str:
    """Resolve an isolated test database URL and refuse to target the dev DB."""
    settings = get_settings()
    explicit_test_url = os.environ.get("TEST_DATABASE_URL")
    dev_url_str = settings.DATABASE_URL

    if explicit_test_url:
        test_url = make_url(explicit_test_url)
    elif dev_url_str:
        dev_url = make_url(dev_url_str)
        test_url = dev_url.set(database=DEFAULT_TEST_DB_NAME)
    else:
        raise RuntimeError(
            "Configure DATABASE_URL in backend/.env or set TEST_DATABASE_URL "
            "to run PostgreSQL + PostGIS tests."
        )

    if dev_url_str and test_url.database == make_url(dev_url_str).database:
        raise RuntimeError("Refusing to run tests against the development database.")
    if not test_url.database or "test" not in test_url.database.lower():
        raise RuntimeError(
            f"Refusing to run tests against non-test database: {test_url.database!r}"
        )

    return test_url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Ensure the isolated test database exists and is migrated to Alembic head."""
    url_str = _resolve_test_database_url()
    url = make_url(url_str)

    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": url.database},
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin_engine.dispose()

    env = os.environ.copy()
    env["DATABASE_URL"] = url_str
    env["JWT_SECRET_KEY"] = TEST_JWT_SECRET
    alembic_bin = Path(BACKEND_DIR) / ".venv" / "bin" / "alembic"
    proc = subprocess.run(
        [str(alembic_bin), "-c", str(Path(BACKEND_DIR) / "alembic.ini"), "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Alembic upgrade failed for test DB:\n{proc.stderr}\n{proc.stdout}")

    return url_str


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Generator[Engine, None, None]:
    """Session-scoped SQLAlchemy engine connected to the isolated test DB."""
    engine = create_engine(test_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def configure_test_jwt_secret(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest):
    """Ensure tests outside test_foundation use deterministic test JWT secret and fresh rate limits."""
    rate_limiter.reset()
    if "test_foundation" in request.node.nodeid:
        yield
        rate_limiter.reset()
        return
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("REFRESH_COOKIE_SECURE", "false")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("RATE_LIMIT_BACKEND", "memory")
    monkeypatch.setenv("ML_AUTO_PREDICT_ON_CREATE", "false")
    get_settings.cache_clear()
    yield
    rate_limiter.reset()
    redis_rate_limiter.set_client(None)
    get_settings.cache_clear()


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provide a clean test DB session; truncate transactional tables on teardown."""
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = testing_session_local()
    try:
        current_db = session.execute(text("SELECT current_database()")).scalar_one()
        assert "test" in str(current_db).lower(), f"Safety check failed: {current_db}"
        yield session
    finally:
        session.rollback()
        session.execute(
            text(
                "TRUNCATE TABLE prediction_review_logs, issue_predictions, "
                "idempotency_keys, uploaded_images, notifications, "
                "issue_assignments, issue_status_history, civic_issues, "
                "category_department_mappings, government_official_assignments, "
                "government_departments, jurisdictions, government_authorities, "
                "refresh_tokens, users RESTART IDENTITY CASCADE"
            )
        )
        session.commit()
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test DB session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_categories(db_session: Session) -> dict[str, IssueCategory]:
    """Return seeded issue categories keyed by name."""
    categories = db_session.scalars(select(IssueCategory).order_by(IssueCategory.id)).all()
    return {cat.name: cat for cat in categories}


@pytest.fixture()
def citizen_user(db_session: Session) -> User:
    """Create a test citizen account."""
    user = User(
        full_name="Asha Citizen",
        email="citizen@example.com",
        hashed_password=hash_password("CitizenPass123"),
        phone_number="+919876543210",
        role=UserRole.CITIZEN,
        is_active=True,
        is_verified=False,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def other_citizen_user(db_session: Session) -> User:
    """Create a second citizen account for authorization isolation tests."""
    user = User(
        full_name="Vikram Citizen",
        email="other.citizen@example.com",
        hashed_password=hash_password("OtherPass123"),
        role=UserRole.CITIZEN,
        is_active=True,
        is_verified=False,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def admin_user(db_session: Session) -> User:
    """Create a test administrator account."""
    user = User(
        full_name="Meera Admin",
        email="admin@example.com",
        hashed_password=hash_password("AdminPass123"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login_and_get_headers(
    client: TestClient,
    *,
    email: str,
    password: str,
) -> tuple[dict[str, str], dict]:
    """Helper logging in via /api/v1/auth/login and returning Bearer headers + body."""
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body
