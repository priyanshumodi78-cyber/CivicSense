"""Production HTTP middlewares: correlation IDs, body-size limits, security headers."""

import re
import time
from uuid import uuid4

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.config import get_settings
from app.core.logging import get_logger, request_id_var

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_logger = get_logger("http")


class ProductionHardeningMiddleware(BaseHTTPMiddleware):
    """Attach correlation ID, enforce body-size limits, log safely, set security headers."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming_id if _SAFE_REQUEST_ID_RE.match(incoming_id) else uuid4().hex
        token = request_id_var.set(req_id)
        start = time.perf_counter()

        try:
            # Reject oversized payloads before reading into memory.
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    if int(content_length) > settings.MAX_REQUEST_BODY_BYTES:
                        resp = JSONResponse(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            content={
                                "error": {
                                    "code": "PAYLOAD_TOO_LARGE",
                                    "message": "Request payload exceeds the maximum allowed size.",
                                    "details": None,
                                }
                            },
                        )
                        resp.headers["X-Request-ID"] = req_id
                        _apply_security_headers(resp)
                        return resp
                except ValueError:
                    pass

            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            response.headers["X-Request-ID"] = req_id
            _apply_security_headers(response)

            # Never log query strings, headers, cookies, or bodies.
            _logger.info(
                "%s %s -> %d (%.2f ms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_var.reset(token)


def _apply_security_headers(response: Response) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=(self)",
    )
