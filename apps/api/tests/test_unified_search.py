from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from localmate.main import app
from localmate.modules.search.provider import ProviderPolicy
from localmate.modules.search.schemas import SearchQuery
from localmate.modules.stays.models import AccommodationType
from localmate.modules.stays.provider import LocalOnlyStaysProvider, StaySearchRequest
from localmate.modules.stays.schemas import SaveStayRequest


def test_search_query_validates_geo_dates_and_price() -> None:
    with pytest.raises(ValidationError):
        SearchQuery(latitude=10)
    with pytest.raises(ValidationError):
        SearchQuery(west=1, south=2)
    with pytest.raises(ValidationError):
        SearchQuery(check_in=date(2027, 1, 2), check_out=date(2027, 1, 1))
    with pytest.raises(ValidationError):
        SearchQuery(min_price=200, max_price=100)


def test_provider_policy_enforces_expiration_and_licence() -> None:
    assert (
        ProviderPolicy(cache_allowed=True, storage_allowed=False, ttl_seconds=300).ttl_seconds
        == 300
    )
    with pytest.raises(ValueError):
        ProviderPolicy(cache_allowed=False, storage_allowed=False, ttl_seconds=300)
    with pytest.raises(ValueError):
        ProviderPolicy(cache_allowed=True, storage_allowed=True, ttl_seconds=None)


@pytest.mark.asyncio
async def test_stays_provider_contract() -> None:
    provider = LocalOnlyStaysProvider()
    request = StaySearchRequest(
        query="Goa",
        check_in=None,
        check_out=None,
        guests=2,
        rooms=1,
        accommodation_types=(AccommodationType.HOTEL,),
    )
    assert await provider.search(request) == []
    assert provider.storage_allowed is True


def test_wishlist_reference_validation() -> None:
    with pytest.raises(ValidationError):
        SaveStayRequest()
    with pytest.raises(ValidationError):
        SaveStayRequest(
            provider="demo", provider_stay_id="x", stay_id="7a926775-ea57-4583-9477-9f65191c2538"
        )


def test_unified_search_validation_precedes_database() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/search?latitude=10").status_code == 422
    assert client.get("/api/v1/search?check_in=2027-01-01").status_code == 422
    assert client.get("/api/v1/search?west=5&south=4&east=2&north=6").status_code == 422
