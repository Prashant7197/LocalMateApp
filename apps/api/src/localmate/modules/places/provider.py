from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

import httpx

from localmate.core.config import Settings


@dataclass(frozen=True)
class ProviderMedia:
    url: str
    attribution: str | None = None
    attribution_url: str | None = None


@dataclass(frozen=True)
class ProviderPlace:
    provider: str
    provider_place_id: str
    name: str
    latitude: float
    longitude: float
    category: str | None = None
    address: str | None = None
    description: str | None = None
    opening_hours: dict[str, object] = field(default_factory=dict)
    media: list[ProviderMedia] = field(default_factory=list)
    attribution: str = ""
    source_url: str | None = None


class PlacesProvider(Protocol):
    name: str
    cache_allowed: bool

    async def search(
        self, query: str, latitude: float | None, longitude: float | None, limit: int
    ) -> list[ProviderPlace]: ...

    async def details(self, provider_place_id: str) -> ProviderPlace: ...


class LocalOnlyProvider:
    name = "local"
    cache_allowed = True

    async def search(
        self, query: str, latitude: float | None, longitude: float | None, limit: int
    ) -> list[ProviderPlace]:
        return []

    async def details(self, provider_place_id: str) -> ProviderPlace:
        raise LookupError("Provider place not found")


class GooglePlacesProvider:
    name = "google"
    cache_allowed = False

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def search(
        self, query: str, latitude: float | None, longitude: float | None, limit: int
    ) -> list[ProviderPlace]:
        body: dict[str, object] = {"textQuery": query, "maxResultCount": min(limit, 20)}
        if latitude is not None and longitude is not None:
            body["locationBias"] = {
                "circle": {"center": {"latitude": latitude, "longitude": longitude}, "radius": 5000}
            }
        headers = {
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.location,places.formattedAddress,"
                "places.primaryType,places.googleMapsUri"
            ),
        }
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://places.googleapis.com/v1/places:searchText", json=body, headers=headers
            )
            response.raise_for_status()
        return [self._parse(item) for item in response.json().get("places", [])]

    async def details(self, provider_place_id: str) -> ProviderPlace:
        headers = {
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": (
                "id,displayName,location,formattedAddress,primaryType,googleMapsUri,"
                "regularOpeningHours,editorialSummary"
            ),
        }
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"https://places.googleapis.com/v1/places/{provider_place_id}", headers=headers
            )
            response.raise_for_status()
        return self._parse(response.json())

    def _parse(self, item: dict[str, Any]) -> ProviderPlace:
        location = item.get("location", {})
        display = item.get("displayName", {})
        summary = item.get("editorialSummary", {})
        return ProviderPlace(
            provider=self.name,
            provider_place_id=str(item["id"]),
            name=str(display.get("text", "")),
            latitude=float(location.get("latitude", 0)),
            longitude=float(location.get("longitude", 0)),
            category=str(item.get("primaryType") or ""),
            address=str(item.get("formattedAddress") or ""),
            description=str(summary.get("text", "")),
            opening_hours=dict(item.get("regularOpeningHours", {})),
            attribution="Google Maps",
            source_url=str(item.get("googleMapsUri") or ""),
        )


class MapboxPlacesProvider:
    name = "mapbox"
    cache_allowed = False

    def __init__(self, token: str) -> None:
        self.token = token

    async def search(
        self, query: str, latitude: float | None, longitude: float | None, limit: int
    ) -> list[ProviderPlace]:
        params: dict[str, str | int] = {
            "q": query,
            "access_token": self.token,
            "limit": min(limit, 10),
        }
        if latitude is not None and longitude is not None:
            params["proximity"] = f"{longitude},{latitude}"
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                "https://api.mapbox.com/search/searchbox/v1/forward", params=params
            )
            response.raise_for_status()
        attribution = str(response.json().get("attribution", "© Mapbox © OpenStreetMap"))
        return [self._parse(item, attribution) for item in response.json().get("features", [])]

    async def details(self, provider_place_id: str) -> ProviderPlace:
        raise LookupError("Mapbox Search Box details require a session-scoped retrieve token")

    def _parse(self, item: dict[str, Any], attribution: str) -> ProviderPlace:
        geometry = item.get("geometry", {})
        coordinates = geometry.get("coordinates", [0, 0])
        properties = item.get("properties", {})
        return ProviderPlace(
            provider=self.name,
            provider_place_id=str(properties.get("mapbox_id") or item.get("id")),
            name=str(properties.get("name") or ""),
            longitude=float(coordinates[0]),
            latitude=float(coordinates[1]),
            category=str(properties.get("poi_category", "")),
            address=str(properties.get("full_address", "")),
            attribution=attribution,
        )


def places_provider(settings: Settings) -> PlacesProvider:
    if settings.maps_provider == "google" and settings.google_maps_api_key:
        return GooglePlacesProvider(settings.google_maps_api_key)
    if settings.maps_provider == "mapbox" and settings.mapbox_access_token:
        return MapboxPlacesProvider(settings.mapbox_access_token)
    return LocalOnlyProvider()


def provider_place_dict(place: ProviderPlace) -> dict[str, object]:
    return asdict(place)
