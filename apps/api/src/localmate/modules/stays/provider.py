from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from localmate.modules.stays.models import AccommodationType


@dataclass(frozen=True)
class StaySearchRequest:
    query: str | None
    check_in: date | None
    check_out: date | None
    guests: int
    rooms: int
    accommodation_types: tuple[AccommodationType, ...] = ()
    min_price: float | None = None
    max_price: float | None = None
    min_rating: float | None = None
    amenities: tuple[str, ...] = ()
    latitude: float | None = None
    longitude: float | None = None
    radius_meters: int | None = None
    limit: int = 20


@dataclass(frozen=True)
class ProviderStay:
    provider: str
    provider_stay_id: str
    name: str
    latitude: float
    longitude: float
    accommodation_type: AccommodationType
    attribution: str
    address: str | None = None
    price: float | None = None
    currency: str | None = None
    rating: float | None = None
    amenities: tuple[str, ...] = field(default_factory=tuple)
    source_url: str | None = None


class StaysProvider(Protocol):
    name: str
    cache_allowed: bool
    storage_allowed: bool

    async def search(self, request: StaySearchRequest) -> list[ProviderStay]: ...


class LocalOnlyStaysProvider:
    name = "local"
    cache_allowed = True
    storage_allowed = True

    async def search(self, request: StaySearchRequest) -> list[ProviderStay]:
        return []
