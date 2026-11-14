from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text

from localmate.api.router import api_router
from localmate.core.config import get_settings
from localmate.core.logging import configure_logging
from localmate.core.middleware import (
    CorrelationIdMiddleware,
    RequestLimitMiddleware,
    SecurityHeadersMiddleware,
)
from localmate.core.observability import configure_observability, metrics_response
from localmate.db.session import engine

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(
    title="LocalMate AI API",
    version="0.7.0",
    description=(
        "LocalMate's versioned marketplace API. Phase 7 adds provider-neutral payments, "
        "Stripe authorization and capture, refunds, wallets, payouts, and accounting. "
        "Bearer tokens are JWT access "
        "tokens; refresh tokens are opaque, rotated, and never exposed in logs or persistence."
    ),
    contact={"name": "LocalMate Platform Team"},
    license_info={"name": "Proprietary"},
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None if settings.environment == "production" else "/redoc",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(
        dict.fromkeys(
            [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                settings.web_base_url.rstrip("/"),
            ]
        )
    ),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-ID"],
    expose_headers=["X-Correlation-ID"],
    max_age=600,
)
app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLimitMiddleware, settings=settings)
configure_observability(app, settings)
app.include_router(api_router, prefix="/api/v1")


@app.exception_handler(Exception)
async def errors(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> dict[str, str]:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        redis = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        try:
            await redis.ping()
        finally:
            await redis.aclose()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Required dependency unavailable") from exc
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
async def metrics(x_metrics_token: str | None = Header(default=None)) -> Response:
    if settings.metrics_token and x_metrics_token != settings.metrics_token:
        raise HTTPException(status_code=404)
    return metrics_response()
