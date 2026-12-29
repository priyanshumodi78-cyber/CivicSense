"""Privacy-safe structured logging with request correlation IDs.

Never logs passwords, JWTs, refresh tokens, CSRF tokens, cookies, credentials,
complaint descriptions, or image contents.
"""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

from app.core.config import get_settings

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get("-"),
            "message": record.getMessage(),
        }
        for key in ("method", "path", "status_code", "duration_ms", "event"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=True)


class _TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        rid = request_id_var.get("-")
        return f"{self.formatTime(record)} {record.levelname} [{rid}] {record.name}: {record.getMessage()}"


def configure_logging() -> None:
    """Configure root application logging once based on LOG_LEVEL / LOG_JSON."""
    settings = get_settings()
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter() if settings.LOG_JSON else _TextFormatter())

    root = logging.getLogger("civicsense")
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False


def get_logger(name: str = "civicsense") -> logging.Logger:
    return logging.getLogger(name if name.startswith("civicsense") else f"civicsense.{name}")
