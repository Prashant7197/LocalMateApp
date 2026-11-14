import time
from uuid import uuid4

import structlog
from fastapi import Request
from redis.asyncio import Redis
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from localmate.api.dependencies import request_ip
from localmate.core.config import Settings


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        value = request.headers.get("X-Correlation-ID", str(uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=value)
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = value
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Cache-Control": "no-store"
                if request.url.path.startswith("/api/")
                else response.headers.get("Cache-Control", "no-cache"),
            }
        )
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        return response


class RequestLimitMiddleware(BaseHTTPMiddleware):
    _fallback: dict[str, tuple[int, float]] = {}

    def __init__(self, app: object, settings: Settings) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        content_length = int(request.headers.get("content-length", "0") or 0)
        if content_length > self.settings.request_body_limit_bytes:
            return Response("Request body too large", status_code=413)
        key = f"rate:global:{request_ip(request)}"
        limited = False
        redis = Redis.from_url(
            self.settings.redis_url, socket_connect_timeout=0.2, socket_timeout=0.2
        )
        try:
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, self.settings.global_rate_window_seconds)
            limited = count > self.settings.global_rate_limit
        except Exception:
            now = time.monotonic()
            count, reset = self._fallback.get(
                key, (0, now + self.settings.global_rate_window_seconds)
            )
            if now >= reset:
                count, reset = 0, now + self.settings.global_rate_window_seconds
            count += 1
            self._fallback[key] = (count, reset)
            limited = count > self.settings.global_rate_limit
        finally:
            await redis.aclose()
        if limited:
            return Response(
                "Too many requests",
                status_code=429,
                headers={"Retry-After": str(self.settings.global_rate_window_seconds)},
            )
        return await call_next(request)
