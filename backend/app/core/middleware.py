import logging
import time
import uuid
from collections import defaultdict
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings

logger = logging.getLogger("haggle.access")

MAX_BODY_BYTES = 1024 * 1024  # 1 MB


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Applies standard defensive HTTP security headers to all responses.
    """
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        if settings.ENVIRONMENT == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response


class RequestLoggingAndTracingMiddleware(BaseHTTPMiddleware):
    """
    Attaches unique X-Request-ID correlation headers and logs structured request metrics.
    Never logs authorization headers, passwords, or secrets.
    """
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        start_time = time.perf_counter()

        client_ip = request.client.host if request.client else "unknown"

        response: Response = await call_next(request)

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        response.headers["X-Request-ID"] = req_id

        # Log sanitized access metrics
        logger.info(
            f"request_id={req_id} client_ip={client_ip} method={request.method} "
            f"path={request.url.path} status={response.status_code} duration_ms={duration_ms}"
        )

        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """
    Rejects incoming requests whose Content-Length exceeds 1 MB with HTTP 413.
    """
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("Content-Length")
        if content_length:
            try:
                length = int(content_length)
                if length > MAX_BODY_BYTES:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request payload exceeds maximum permitted size of 1MB."}
                    )
            except ValueError:
                pass

        return await call_next(request)


class InMemoryRateLimiterMiddleware(BaseHTTPMiddleware):
    """
    Lightweight in-memory sliding-window rate limiter for sensitive endpoints.
    Tracks hit counts per client IP over rolling windows.
    """
    # Path prefix -> (max_requests, window_seconds)
    RATE_LIMITS = {
        "/api/v1/auth/login": (10, 60),
        "/api/v1/payments": (30, 60),
    }

    def __init__(self, app):
        super().__init__(app)
        # Store: key -> list of timestamps
        self._history: dict[str, list[float]] = defaultdict(list)

    def _is_rate_limited(self, key: str, max_requests: int, window: int) -> bool:
        now = time.time()
        timestamps = self._history[key]
        # Purge entries older than window
        self._history[key] = [t for t in timestamps if now - t < window]
        if len(self._history[key]) >= max_requests:
            return True
        self._history[key].append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        client_ip = request.client.host if request.client else "127.0.0.1"

        # Keep limits sensible so development / automated tests are not blocked
        if client_ip in ("testclient",) and settings.ENVIRONMENT != "production":
            return await call_next(request)

        for prefix, (max_reqs, window_secs) in self.RATE_LIMITS.items():
            if path.startswith(prefix):
                key = f"{client_ip}:{prefix}"
                if self._is_rate_limited(key, max_reqs, window_secs):
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": str(window_secs)},
                        content={"detail": "Rate limit exceeded. Please wait before retrying."}
                    )
                break

        return await call_next(request)
