"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Centralized runtime settings with no hardcoded secrets or credentials."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "CivicSense API"
    ENVIRONMENT: Literal["development", "testing", "staging", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False
    MAX_REQUEST_BODY_BYTES: int = 12 * 1024 * 1024  # 12 MB (10 MB upload + multipart overhead)

    # Strict origin allowlist — required when allow_credentials=True
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # Database (configured via backend/.env — never hardcode credentials)
    DATABASE_URL: Optional[str] = None
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT_SECONDS: int = 30
    DB_POOL_RECYCLE_SECONDS: int = 1800

    # Authentication / JWT (configured via backend/.env — required in auth phase)
    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Refresh cookie & CSRF double-submit cookie settings
    REFRESH_COOKIE_NAME: str = "civicsense_refresh"
    REFRESH_COOKIE_PATH: str = "/api/v1/auth"
    REFRESH_COOKIE_SECURE: bool = False  # Must be True behind HTTPS in production
    REFRESH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    CSRF_COOKIE_NAME: str = "civicsense_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"

    # Upload settings
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_IMAGE_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]

    # Idempotency & Rate Limiting (in-memory for dev/test; Redis for multi-worker prod)
    IDEMPOTENCY_TTL_HOURS: int = 24
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_BACKEND: Literal["memory", "redis"] = "memory"
    REDIS_URL: Optional[str] = None
    RATE_LIMIT_REDIS_KEY_PREFIX: str = "civicsense:rl"
    RATE_LIMIT_FAIL_CLOSED_SCOPES: list[str] = [
        "auth_register",
        "auth_login",
        "auth_refresh",
        "issue_create",
        "upload_image",
    ]
    TRUSTED_PROXY_IPS: list[str] = []
    RATE_LIMIT_REGISTER_MAX: int = 5
    RATE_LIMIT_REGISTER_WINDOW_SECONDS: int = 300
    RATE_LIMIT_LOGIN_MAX: int = 10
    RATE_LIMIT_LOGIN_WINDOW_SECONDS: int = 60
    RATE_LIMIT_REFRESH_MAX: int = 30
    RATE_LIMIT_REFRESH_WINDOW_SECONDS: int = 60
    RATE_LIMIT_ISSUE_CREATE_MAX: int = 15
    RATE_LIMIT_ISSUE_CREATE_WINDOW_SECONDS: int = 60
    RATE_LIMIT_UPLOAD_MAX: int = 20
    RATE_LIMIT_UPLOAD_WINDOW_SECONDS: int = 60
    RATE_LIMIT_NOTIFICATION_MUTATION_MAX: int = 60
    RATE_LIMIT_NOTIFICATION_MUTATION_WINDOW_SECONDS: int = 60

    # Hybrid AI/ML settings (Phase 4)
    # No trained checkpoint is shipped yet; dev baseline mode is explicitly labelled.
    ML_ENABLED: bool = True
    ML_AUTO_PREDICT_ON_CREATE: bool = True
    ML_DEV_BASELINE_ENABLED: bool = True
    ML_MODEL_DIR: str = "./ml_artifacts"
    ML_VISION_CHECKPOINT: Optional[str] = None
    ML_VISION_ARCH: Literal["mobilenet_v3_small", "resnet18"] = "mobilenet_v3_small"
    ML_NLP_ARTIFACT: Optional[str] = None
    ML_SEVERITY_ARTIFACT: Optional[str] = None
    ML_MODEL_PATH: Optional[str] = None
    ML_MODEL_VERSION: Optional[str] = None
    ML_DEVICE: str = "cpu"
    ML_MIN_IMAGE_DIM: int = 32
    ML_MAX_IMAGE_DIM: int = 8192
    ML_REVIEW_CONFIDENCE_THRESHOLD: float = 0.85
    RATE_LIMIT_ML_PREDICT_MAX: int = 15
    RATE_LIMIT_ML_PREDICT_WINDOW_SECONDS: int = 60

    # Analytics settings (Phase 5)
    ANALYTICS_MAX_DATE_RANGE_DAYS: int = 366
    RATE_LIMIT_ANALYTICS_MAX: int = 60
    RATE_LIMIT_ANALYTICS_WINDOW_SECONDS: int = 60

    @field_validator(
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "REDIS_URL",
        "ML_VISION_CHECKPOINT",
        "ML_NLP_ARTIFACT",
        "ML_SEVERITY_ARTIFACT",
        "ML_MODEL_PATH",
        "ML_MODEL_VERSION",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value: Optional[str]) -> Optional[str]:
        """Normalize empty or whitespace-only optional env vars to None."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def reject_wildcard_origin(cls, origins: list[str]) -> list[str]:
        """Disallow wildcard '*' because CORS runs with allow_credentials=True."""
        cleaned = [origin.strip().rstrip("/") for origin in origins if origin.strip()]
        if "*" in cleaned:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' when allow_credentials=True. "
                "Specify explicit frontend origins."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_cookie_security(self) -> "Settings":
        """Enforce browser requirement that SameSite=None cookies set Secure=True."""
        if self.REFRESH_COOKIE_SAMESITE == "none" and not self.REFRESH_COOKIE_SECURE:
            raise ValueError(
                "REFRESH_COOKIE_SECURE must be True when REFRESH_COOKIE_SAMESITE='none'."
            )
        if self.RATE_LIMIT_BACKEND == "redis" and not self.REDIS_URL:
            raise ValueError(
                "REDIS_URL must be configured when RATE_LIMIT_BACKEND='redis'."
            )
        return self

    def validate_production_settings(self) -> None:
        """Fail fast at startup if production runs with missing or insecure configuration.

        Never includes secret values in raised error messages.
        """
        if self.ENVIRONMENT != "production":
            return

        errors: list[str] = []
        if self.DEBUG:
            errors.append("DEBUG must be false in production.")
        if not self.DATABASE_URL or "CHANGE_ME" in self.DATABASE_URL:
            errors.append("DATABASE_URL must be set to a real PostgreSQL connection string.")
        if (
            not self.JWT_SECRET_KEY
            or len(self.JWT_SECRET_KEY) < 32
            or "CHANGE_ME" in self.JWT_SECRET_KEY
        ):
            errors.append("JWT_SECRET_KEY must be set to a random secret of at least 32 characters.")
        if not self.REFRESH_COOKIE_SECURE:
            errors.append("REFRESH_COOKIE_SECURE must be true in production (HTTPS).")
        if not self.CORS_ORIGINS:
            errors.append("CORS_ORIGINS must specify at least one explicit production origin.")
        elif any(not origin.startswith("https://") for origin in self.CORS_ORIGINS):
            errors.append("All CORS_ORIGINS entries must use https:// in production.")
        if self.RATE_LIMIT_BACKEND == "redis" and not self.REDIS_URL:
            errors.append("REDIS_URL must be configured when RATE_LIMIT_BACKEND='redis'.")
        if errors:
            raise ValueError("Invalid production configuration: " + " ".join(errors))


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
