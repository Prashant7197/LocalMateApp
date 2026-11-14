from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from localmate.main import app
from localmate.modules.places.provider import (
    GooglePlacesProvider,
    MapboxPlacesProvider,
    ProviderPlace,
)
from localmate.modules.places.schemas import Coordinates, PlaceCreate, PlaceResult, SavePlaceRequest
from localmate.modules.places.service import PlacesService


def test_restricted_providers_disable_cross_request_cache() -> None:
    assert GooglePlacesProvider("test").cache_allowed is False
    assert MapboxPlacesProvider("test").cache_allowed is False


def test_provider_deduplication_uses_name_and_proximity() -> None:
    local = [
        PlaceResult(
            id=str(uuid4()),
            source="localmate",
            name="The Secret Cafe",
            coordinates=Coordinates(latitude=19.0, longitude=72.9),
            attribution="LocalMate curated",
        )
    ]
    duplicate = ProviderPlace(
        provider="google",
        provider_place_id="provider-1",
        name="The Secret Café!",
        latitude=19.0001,
        longitude=72.9001,
        attribution="Google Maps",
    )
    distinct = ProviderPlace(
        provider="google",
        provider_place_id="provider-2",
        name="Different Place",
        latitude=19.0001,
        longitude=72.9001,
        attribution="Google Maps",
    )
    assert PlacesService._deduplicate(local, [duplicate, distinct]) == [distinct]


def test_hidden_gem_and_saved_reference_validation() -> None:
    with pytest.raises(ValidationError):
        PlaceCreate(
            destination_id=uuid4(),
            category_id=uuid4(),
            name="Quiet steps",
            slug="quiet-steps",
            coordinates=Coordinates(latitude=19, longitude=72.9),
            hidden_gem=True,
        )
    with pytest.raises(ValidationError):
        SavePlaceRequest()
    with pytest.raises(ValidationError):
        SavePlaceRequest(place_id=uuid4(), provider="google", provider_place_id="x")


def test_search_coordinate_and_bbox_validation_precedes_database() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/places/search?latitude=10").status_code == 422
    assert client.get("/api/v1/places/search?west=1&south=2").status_code == 422


def test_admin_curation_requires_authentication() -> None:
    response = TestClient(app).post("/api/v1/admin/places", json={})
    assert response.status_code == 401
