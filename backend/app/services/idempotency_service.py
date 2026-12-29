"""Database-backed idempotency helper preventing duplicate complaint submissions."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ConflictError
from app.models.idempotency_key import IdempotencyKey


def normalize_idempotency_key(raw_key: str | None) -> str | None:
    """Validate and normalize an optional Idempotency-Key request header."""
    if raw_key is None:
        return None
    cleaned = raw_key.strip()
    if not cleaned:
        return None
    if len(cleaned) > 128:
        raise BadRequestError("Idempotency-Key header must not exceed 128 characters.")
    return cleaned


def compute_request_hash(payload_dict: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash over canonical JSON payload."""
    canonical = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_existing_idempotency_response(
    db: Session,
    *,
    user_id: UUID,
    key: str,
    request_hash: str,
) -> dict[str, Any] | None:
    """Return cached response JSON for matching unexpired key, or raise 409 on payload mismatch.

    Deletes expired key rows lazily so the same key can be reused safely after TTL.
    """
    now = datetime.now(timezone.utc)
    record = db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
    )
    if record is None:
        return None

    if record.expires_at <= now:
        db.delete(record)
        db.flush()
        return None

    if record.request_hash != request_hash:
        raise ConflictError(
            "Idempotency-Key has already been used with a different request payload."
        )

    return record.response_json


def store_idempotency_record(
    db: Session,
    *,
    user_id: UUID,
    key: str,
    request_hash: str,
    issue_id: UUID,
    status_code: int,
    response_json: dict[str, Any],
) -> None:
    """Stage an IdempotencyKey record within the active caller transaction."""
    ttl_hours = max(1, get_settings().IDEMPOTENCY_TTL_HOURS)
    record = IdempotencyKey(
        user_id=user_id,
        key=key,
        request_hash=request_hash,
        issue_id=issue_id,
        status_code=status_code,
        response_json=response_json,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
    )
    db.add(record)
