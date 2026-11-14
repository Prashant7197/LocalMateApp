import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from redis.asyncio import Redis

from localmate.api.dependencies import request_ip
from localmate.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


async def auth_rate_limit(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    key = f"rate:auth:{request.url.path}:{request_ip(request)}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, settings.auth_rate_window_seconds)
        if count > settings.auth_rate_limit:
            raise HTTPException(status_code=429, detail="Too many authentication attempts")
    except HTTPException:
        raise
    except Exception:
        logger.warning("authentication rate limiter unavailable; request allowed")
    finally:
        await redis.aclose()


AuthRateLimited = Annotated[None, Depends(auth_rate_limit)]
