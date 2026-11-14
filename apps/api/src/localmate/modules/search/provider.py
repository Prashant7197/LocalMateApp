from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderPolicy:
    """Licence capabilities must be declared by every external adapter."""

    cache_allowed: bool
    storage_allowed: bool
    ttl_seconds: int | None
    attribution_required: bool = True

    def __post_init__(self) -> None:
        if not self.cache_allowed and self.ttl_seconds is not None:
            raise ValueError("A non-cacheable provider cannot declare a cache TTL")
        if self.cache_allowed and (self.ttl_seconds is None or self.ttl_seconds <= 0):
            raise ValueError("Cacheable providers require a positive TTL")


class MapProvider(Protocol):
    name: str
    attribution: str


class WeatherProvider(Protocol):
    name: str
    policy: ProviderPolicy

    async def current(self, latitude: float, longitude: float) -> dict[str, object]: ...
