"""FastAPI application entrypoint for CivicSense (modular monolith)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import ProductionHardeningMiddleware
from app.core.rate_limit import check_redis_health
from app.database.session import check_database_readiness, dispose_engine

_logger = get_logger("app")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Validate production settings at startup and dispose DB pools on graceful shutdown."""
    settings = get_settings()
    configure_logging()
    settings.validate_production_settings()
    _logger.info("CivicSense API starting (env=%s)", settings.ENVIRONMENT)
    try:
        yield
    finally:
        dispose_engine()
        _logger.info("CivicSense API shut down cleanly")


def create_app() -> FastAPI:
    """Application factory configuring metadata, middleware, CORS, error handlers, and routes."""
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.6.0",
        description=(
            "Backend API for CivicSense — Smart Civic Issue Detection "
            "& Resolution Platform (Modular Monolith)."
        ),
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    app.add_middleware(ProductionHardeningMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
            settings.CSRF_HEADER_NAME,
        ],
        expose_headers=["X-Request-ID", "X-Idempotent-Replay", "Retry-After"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health", tags=["System"])
    def health_check() -> dict[str, str]:
        """Backward-compatible liveness probe."""
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "environment": settings.ENVIRONMENT,
        }

    @app.get("/health/live", tags=["System"])
    def liveness_check() -> dict[str, str]:
        """Process liveness probe (zero external dependency checks)."""
        return {"status": "alive"}

    @app.get("/health/ready", tags=["System"])
    def readiness_check() -> JSONResponse:
        """Readiness probe verifying PostgreSQL, PostGIS, and optional Redis safely."""
        db_ok, postgis_ok = check_database_readiness()
        redis_status = check_redis_health()
        ready = db_ok and postgis_ok and (redis_status in ("ok", "not_configured"))
        payload = {
            "status": "ready" if ready else "not_ready",
            "dependencies": {
                "database": "ok" if db_ok else "unavailable",
                "postgis": "ok" if postgis_ok else "unavailable",
                "redis": redis_status,
            },
        }
        return JSONResponse(
            status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload,
        )

    return app


app = create_app()
