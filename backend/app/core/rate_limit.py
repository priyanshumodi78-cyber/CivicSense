"""Multi-worker rate limiting: in-memory (dev/test) and atomic Redis Lua (production).

Security policy when Redis is unavailable:
- Scopes listed in `RATE_LIMIT_FAIL_CLOSED_SCOPES` (auth_register, auth_login,
  auth_refresh, issue_create, upload_image) FAIL CLOSED (HTTP 503) so security
  protections are never silently bypassed during an outage.
- Non-sensitive read scopes log a warning and fail open to preserve availability.
"""

from collections import defaultdict, deque
import math
import threading
import time
from typing import Any, Callable
from uuid import uuid4

from fastapi import Depends, Request, status

from app.core.config import get_settings
from app.core.exceptions import AppError, RateLimitExceededError
from app.core.logging import get_logger

_logger = get_logger("rate_limit")

# Atomic sliding-window Lua script: removes expired hits, checks quota, adds current hit.
# Returns {allowed (1/0), retry_after_seconds}.
_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_requests = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now_ms - window_ms)
local count = redis.call('ZCARD', key)
if count >= max_requests then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if #oldest >= 2 then
        retry_ms = math.max(1000, window_ms - (now_ms - tonumber(oldest[2])))
    end
    return {0, math.ceil(retry_ms / 1000)}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms)
return {1, 0}
"""


class RateLimitBackendUnavailableError(AppError):
    """Raised when a fail-closed scope cannot reach the shared Redis limiter."""

    def __init__(self) -> None:
        super().__init__(
            "Rate limiting service is temporarily unavailable. Please try again shortly.",
            code="SERVICE_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window counter (single-process dev/test)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, *, bucket_key: str, max_requests: int, window_seconds: int) -> None:
        """Record a request hit or raise RateLimitExceededError if over quota."""
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            entries = self._buckets[bucket_key]
            while entries and entries[0] <= cutoff:
                entries.popleft()

            if len(entries) >= max_requests:
                retry_after = math.ceil(window_seconds - (now - entries[0]))
                raise RateLimitExceededError(retry_after_seconds=retry_after)

            entries.append(now)

    def reset(self) -> None:
        """Clear all recorded buckets (primarily for test isolation)."""
        with self._lock:
            self._buckets.clear()


class RedisSlidingWindowRateLimiter:
    """Concurrency-safe shared rate limiter backed by Redis sorted sets + Lua script."""

    def __init__(self, client: Any | None = None) -> None:
        self._client = client
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        settings = get_settings()
        if not settings.REDIS_URL:
            raise RuntimeError("REDIS_URL is not configured.")
        with self._lock:
            if self._client is None:
                import redis

                self._client = redis.Redis.from_url(
                    settings.REDIS_URL,
                    socket_timeout=2,
                    socket_connect_timeout=2,
                    decode_responses=True,
                )
        return self._client

    def set_client(self, client: Any | None) -> None:
        """Replace underlying Redis client (used for isolated tests or graceful reset)."""
        with self._lock:
            self._client = client

    def check(
        self,
        *,
        scope: str,
        bucket_key: str,
        max_requests: int,
        window_seconds: int,
    ) -> None:
        settings = get_settings()
        key = f"{settings.RATE_LIMIT_REDIS_KEY_PREFIX}:{bucket_key}"
        now_ms = int(time.time() * 1000)
        window_ms = max(1, window_seconds) * 1000
        member = f"{now_ms}-{uuid4().hex}"

        try:
            client = self._get_client()
            result = client.eval(
                _REDIS_SLIDING_WINDOW_LUA,
                1,
                key,
                now_ms,
                window_ms,
                max_requests,
                member,
            )
            allowed = int(result[0])
            retry_after = int(result[1])
        except Exception as exc:
            fail_closed = scope in settings.RATE_LIMIT_FAIL_CLOSED_SCOPES
            _logger.warning(
                "Redis rate limiter failure for scope=%s (fail_closed=%s, err=%s)",
                scope,
                fail_closed,
                type(exc).__name__,
            )
            if fail_closed:
                raise RateLimitBackendUnavailableError() from exc
            return

        if allowed != 1:
            raise RateLimitExceededError(retry_after_seconds=max(1, retry_after))


rate_limiter = SlidingWindowRateLimiter()
redis_rate_limiter = RedisSlidingWindowRateLimiter()


def check_redis_health() -> str:
    """Return 'not_configured', 'ok', or 'unavailable' without leaking Redis URL/auth."""
    settings = get_settings()
    if settings.RATE_LIMIT_BACKEND != "redis":
        return "not_configured"
    if not settings.REDIS_URL:
        return "unavailable"
    try:
        client = redis_rate_limiter._get_client()
        return "ok" if client.ping() else "unavailable"
    except Exception:
        return "unavailable"


def _enforce_limit(*, scope: str, bucket_key: str, max_requests: int, window_seconds: int) -> None:
    settings = get_settings()
    if settings.RATE_LIMIT_BACKEND == "redis":
        redis_rate_limiter.check(
            scope=scope,
            bucket_key=bucket_key,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )
    else:
        rate_limiter.check(
            bucket_key=bucket_key,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )


def get_client_ip(request: Request) -> str:
    """Extract client IP safely.

    Only trusts `X-Forwarded-For` when the immediate peer address is explicitly
    listed in `TRUSTED_PROXY_IPS`, preventing arbitrary IP spoofing.
    """
    settings = get_settings()
    peer_ip = request.client.host if request.client else "unknown"

    if peer_ip in settings.TRUSTED_PROXY_IPS:
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            first_hop = forwarded_for.split(",")[0].strip()
            if first_hop:
                return first_hop

    return peer_ip


def rate_limit_by_ip(
    *,
    scope: str,
    max_requests_attr: str,
    window_seconds_attr: str,
) -> Callable[[Request], None]:
    """Build a FastAPI dependency limiting requests per client IP."""

    def _dependency(request: Request) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return
        max_requests = int(getattr(settings, max_requests_attr))
        window_seconds = int(getattr(settings, window_seconds_attr))
        client_ip = get_client_ip(request)
        _enforce_limit(
            scope=scope,
            bucket_key=f"{scope}:ip:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return _dependency


def rate_limit_by_user(
    *,
    scope: str,
    max_requests_attr: str,
    window_seconds_attr: str,
    user_dependency,
):
    """Build a FastAPI dependency limiting requests per authenticated user ID."""

    def _dependency(request: Request, current_user=Depends(user_dependency)) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return
        max_requests = int(getattr(settings, max_requests_attr))
        window_seconds = int(getattr(settings, window_seconds_attr))
        key = (
            f"{scope}:user:{current_user.id}"
            if current_user
            else f"{scope}:ip:{get_client_ip(request)}"
        )
        _enforce_limit(
            scope=scope,
            bucket_key=key,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return _dependency
