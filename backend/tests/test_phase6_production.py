"""Phase 6 Production Readiness tests: config, health, Redis limiter, cleanup, middleware."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading
import time
from uuid import uuid4

from fastapi.testclient import TestClient
from geoalchemy2.elements import WKTElement
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import (
    RateLimitBackendUnavailableError,
    RedisSlidingWindowRateLimiter,
    redis_rate_limiter,
)
from app.core.exceptions import RateLimitExceededError
from app.main import create_app
from app.models import (
    CivicIssue,
    IssueCategory,
    IssueSeverity,
    IssueStatus,
    UploadedImage,
    User,
)
from app.services.image_cleanup_service import cleanup_orphan_images
from app.services.storage_service import LocalImageStorage


class _FakeAtomicRedis:
    """Thread-safe fake Redis implementing the sliding-window eval() contract."""

    def __init__(self, *, fail: bool = False) -> None:
        self._lock = threading.Lock()
        self._sets: dict[str, list[tuple[int, str]]] = {}
        self.fail = fail

    def ping(self) -> bool:
        if self.fail:
            raise ConnectionError("Simulated Redis outage")
        return True

    def eval(self, _script: str, _numkeys: int, key: str, now_ms: int, window_ms: int, max_requests: int, member: str):
        if self.fail:
            raise ConnectionError("Simulated Redis outage")
        cutoff = now_ms - window_ms
        with self._lock:
            entries = [(ts, m) for ts, m in self._sets.get(key, []) if ts > cutoff]
            if len(entries) >= max_requests:
                oldest_ts = min(ts for ts, _ in entries)
                retry_ms = max(1000, window_ms - (now_ms - oldest_ts))
                self._sets[key] = entries
                return [0, (retry_ms + 999) // 1000]
            entries.append((now_ms, member))
            self._sets[key] = entries
            return [1, 0]


# ---------------------------------------------------------------------------
# 1. Production configuration validation
# ---------------------------------------------------------------------------


def test_production_config_rejects_insecure_values_without_leaking_secrets() -> None:
    secret_marker = "super-short-secret"
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=True,
        DATABASE_URL="postgresql+psycopg://CHANGE_ME_USER:CHANGE_ME_PASS@db:5432/prod",
        JWT_SECRET_KEY=secret_marker,
        REFRESH_COOKIE_SECURE=False,
        CORS_ORIGINS=["http://insecure.example.com"],
    )
    with pytest.raises(ValueError) as exc_info:
        settings.validate_production_settings()

    msg = str(exc_info.value)
    assert "DEBUG must be false" in msg
    assert "DATABASE_URL" in msg
    assert "JWT_SECRET_KEY" in msg
    assert "REFRESH_COOKIE_SECURE" in msg
    assert "https://" in msg
    # Never echo raw secret values in validation errors!
    assert secret_marker not in msg
    assert "CHANGE_ME_PASS" not in msg


def test_production_config_accepts_valid_settings_and_requires_redis_url() -> None:
    valid = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        DATABASE_URL="postgresql+psycopg://appuser:strongpass@db:5432/civicsense",
        JWT_SECRET_KEY="a" * 48,
        REFRESH_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://civicsense.example.gov"],
        RATE_LIMIT_BACKEND="memory",
    )
    valid.validate_production_settings()

    with pytest.raises(ValueError, match="REDIS_URL"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            RATE_LIMIT_BACKEND="redis",
            REDIS_URL=None,
        )


# ---------------------------------------------------------------------------
# 2. Health, readiness, correlation ID, security headers, and body-size limit
# ---------------------------------------------------------------------------


def test_health_live_ready_headers_and_body_size_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "alive"}
    assert "x-request-id" in live.headers
    assert live.headers.get("x-content-type-options") == "nosniff"
    assert live.headers.get("x-frame-options") == "DENY"
    assert live.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # Client-supplied safe correlation ID is echoed back.
    custom = client.get("/health/live", headers={"X-Request-ID": "trace-abc-123"})
    assert custom.headers.get("x-request-id") == "trace-abc-123"

    # Readiness when DB/PostGIS are healthy.
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "check_database_readiness", lambda: (True, True))
    monkeypatch.setattr(main_mod, "check_redis_health", lambda: "not_configured")
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ready",
        "dependencies": {
            "database": "ok",
            "postgis": "ok",
            "redis": "not_configured",
        },
    }

    # Readiness reports 503 safely when DB or Redis fails (no URLs/creds leaked).
    monkeypatch.setattr(main_mod, "check_database_readiness", lambda: (False, False))
    monkeypatch.setattr(main_mod, "check_redis_health", lambda: "unavailable")
    not_ready = client.get("/health/ready")
    assert not_ready.status_code == 503
    assert not_ready.json()["status"] == "not_ready"
    assert "postgresql" not in not_ready.text.lower()
    assert "password" not in not_ready.text.lower()

    # Oversized Content-Length rejected early with 413 JSON envelope.
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "100")
    get_settings.cache_clear()
    too_large = client.post(
        "/api/v1/auth/login",
        headers={"Content-Length": "500"},
        content=b"{}",
    )
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


# ---------------------------------------------------------------------------
# 3. Redis multi-worker atomic rate limiting & fail-closed vs fail-open
# ---------------------------------------------------------------------------


def test_redis_rate_limiter_atomic_concurrency_and_outage_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_BACKEND", "redis")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/15")
    get_settings.cache_clear()

    fake = _FakeAtomicRedis()
    limiter = RedisSlidingWindowRateLimiter(client=fake)

    # Simulate 20 concurrent requests across workers sharing a limit of 5.
    allowed = 0
    rejected = 0
    lock = threading.Lock()

    def hit(_: int) -> None:
        nonlocal allowed, rejected
        try:
            limiter.check(
                scope="auth_login",
                bucket_key="auth_login:ip:203.0.113.10",
                max_requests=5,
                window_seconds=60,
            )
            with lock:
                allowed += 1
        except RateLimitExceededError as exc:
            assert exc.retry_after_seconds >= 1
            with lock:
                rejected += 1

    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(hit, range(20)))

    assert allowed == 5
    assert rejected == 15

    # Outage behavior: security-sensitive auth_login fails CLOSED (503).
    fake.fail = True
    with pytest.raises(RateLimitBackendUnavailableError):
        limiter.check(
            scope="auth_login",
            bucket_key="auth_login:ip:203.0.113.10",
            max_requests=5,
            window_seconds=60,
        )

    # Outage behavior: non-sensitive read scope (analytics) fails OPEN to stay available.
    limiter.check(
        scope="analytics",
        bucket_key="analytics:user:abc",
        max_requests=60,
        window_seconds=60,
    )

    # Reset singleton client cleanly.
    redis_rate_limiter.set_client(None)
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 4. Safe orphan image cleanup (dry-run vs execute)
# ---------------------------------------------------------------------------


def test_orphan_image_cleanup_dry_run_and_safe_deletion(
    db_session: Session,
    citizen_user: User,
    seeded_categories: dict[str, IssueCategory],
    tmp_path: Path,
) -> None:
    storage = LocalImageStorage(base_dir=tmp_path)
    now = datetime.now(timezone.utc)
    old_ts = now - timedelta(hours=48)
    fresh_ts = now - timedelta(hours=1)

    f_attached = f"{uuid4().hex}.png"
    f_orphan_old = f"{uuid4().hex}.jpg"
    f_orphan_missing = f"{uuid4().hex}.webp"
    f_orphan_fresh = f"{uuid4().hex}.png"

    (tmp_path / f_attached).write_bytes(b"attached-image")
    (tmp_path / f_orphan_old).write_bytes(b"old-orphan")
    # f_orphan_missing intentionally absent on disk
    (tmp_path / f_orphan_fresh).write_bytes(b"fresh-orphan")

    db_session.add_all(
        [
            UploadedImage(
                filename=f_attached,
                uploader_id=citizen_user.id,
                content_type="image/png",
                size_bytes=14,
                created_at=old_ts,
            ),
            UploadedImage(
                filename=f_orphan_old,
                uploader_id=citizen_user.id,
                content_type="image/jpeg",
                size_bytes=10,
                created_at=old_ts,
            ),
            UploadedImage(
                filename=f_orphan_missing,
                uploader_id=citizen_user.id,
                content_type="image/webp",
                size_bytes=8,
                created_at=old_ts,
            ),
            UploadedImage(
                filename=f_orphan_fresh,
                uploader_id=citizen_user.id,
                content_type="image/png",
                size_bytes=12,
                created_at=fresh_ts,
            ),
            CivicIssue(
                citizen_id=citizen_user.id,
                category_id=seeded_categories["Pothole"].id,
                title="Complaint referencing image",
                description="Attached image must never be deleted.",
                image_url=f"/api/v1/uploads/images/{f_attached}",
                location=WKTElement("POINT(77.59 12.97)", srid=4326),
                severity=IssueSeverity.MEDIUM,
                status=IssueStatus.REPORTED,
            ),
        ]
    )
    db_session.commit()

    # Dry-run identifies 2 old orphans (1 missing file) and deletes NOTHING.
    dry = cleanup_orphan_images(db_session, storage=storage, retention_hours=24, dry_run=True)
    assert dry.dry_run is True
    assert dry.candidates_found == 2
    assert dry.deleted_db_records == 0
    assert dry.deleted_files == 0
    assert dry.missing_files == 1
    assert (tmp_path / f_orphan_old).is_file()
    assert (tmp_path / f_attached).is_file()

    # Execute deletes only the 2 expired orphans; attached & fresh remain untouched.
    real = cleanup_orphan_images(db_session, storage=storage, retention_hours=24, dry_run=False)
    assert real.dry_run is False
    assert real.candidates_found == 2
    assert real.deleted_db_records == 2
    assert real.deleted_files == 1
    assert real.missing_files == 1
    assert not (tmp_path / f_orphan_old).exists()
    assert (tmp_path / f_attached).is_file()
    assert (tmp_path / f_orphan_fresh).is_file()


def test_app_boots_without_ml_artifacts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ML_ENABLED", "false")
    monkeypatch.delenv("ML_VISION_CHECKPOINT", raising=False)
    monkeypatch.delenv("ML_NLP_ARTIFACT", raising=False)
    get_settings.cache_clear()
    fresh_app = create_app()
    assert fresh_app.version == "0.6.0"
    _ = time.monotonic()
