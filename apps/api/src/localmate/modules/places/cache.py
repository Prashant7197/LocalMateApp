import hashlib
import json
from collections.abc import Sequence

from redis.asyncio import Redis

from localmate.modules.places.provider import ProviderMedia, ProviderPlace


class ProviderResponseCache:
    def __init__(self, redis_url: str, ttl_seconds: int) -> None:
        self.redis = Redis.from_url(redis_url, decode_responses=True)
        self.ttl_seconds = ttl_seconds

    async def get(self, key_parts: Sequence[object]) -> list[ProviderPlace] | None:
        value = await self.redis.get(self._key(key_parts))
        if not value:
            return None
        items = json.loads(value)
        return [
            ProviderPlace(
                **{**item, "media": [ProviderMedia(**media) for media in item.get("media", [])]}
            )
            for item in items
        ]

    async def set(self, key_parts: Sequence[object], places: list[ProviderPlace]) -> None:
        from localmate.modules.places.provider import provider_place_dict

        await self.redis.setex(
            self._key(key_parts),
            self.ttl_seconds,
            json.dumps([provider_place_dict(p) for p in places]),
        )

    async def close(self) -> None:
        await self.redis.aclose()

    @staticmethod
    def _key(parts: Sequence[object]) -> str:
        digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
        return f"places:provider:{digest}"
