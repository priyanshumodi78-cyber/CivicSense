"""SQLAlchemy engine and session management scaffold.

Database connections are created lazily from `DATABASE_URL` so the API
scaffold can start before PostgreSQL is provisioned.
"""

from collections.abc import Generator
from typing import Optional

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Shared declarative base for all SQLAlchemy ORM models."""


_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker[Session]] = None


def get_engine() -> Engine:
    """Return or initialize the SQLAlchemy engine with production pooling settings."""
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.DATABASE_URL or not settings.DATABASE_URL.strip():
            raise RuntimeError(
                "DATABASE_URL is not configured. Copy backend/.env.example to "
                "backend/.env and set your PostgreSQL + PostGIS connection string."
            )
        engine_kwargs: dict[str, object] = {"pool_pre_ping": True}
        if not settings.DATABASE_URL.startswith("sqlite"):
            engine_kwargs.update(
                {
                    "pool_size": settings.DB_POOL_SIZE,
                    "max_overflow": settings.DB_MAX_OVERFLOW,
                    "pool_timeout": settings.DB_POOL_TIMEOUT_SECONDS,
                    "pool_recycle": settings.DB_POOL_RECYCLE_SECONDS,
                }
            )
        _engine = create_engine(settings.DATABASE_URL, **engine_kwargs)
    return _engine


def dispose_engine() -> None:
    """Gracefully dispose the active SQLAlchemy engine pool on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def check_database_readiness() -> tuple[bool, bool]:
    """Check PostgreSQL connectivity and PostGIS availability without leaking details."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            has_postgis = bool(
                conn.execute(
                    text("SELECT 1 FROM pg_extension WHERE extname = 'postgis'")
                ).scalar()
            )
        return True, has_postgis
    except Exception:
        return False, False


def get_session_factory() -> sessionmaker[Session]:
    """Return or initialize the SQLAlchemy session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=get_engine(),
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy database session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
