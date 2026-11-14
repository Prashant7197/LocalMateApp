# Unified destination discovery

Phase 4 exposes `GET /api/v1/search` as a provider-neutral facade. Places, stays,
guides, and experiences remain independent internal modules and are normalized only
at the API boundary. `GET /api/v1/search/autocomplete` searches curated destinations
and places. Existing `/places` collections remain the saved-place API; `/stay-wishlists`
stores stay references.

## Query contract

Search accepts text, coordinates plus `max_distance_meters`, or a complete
`west,south,east,north` boundary. Filters include repeated `categories`, repeated
`accommodation_types`, price range, minimum rating, repeated amenities, check-in,
check-out, guests, and rooms. Sorting supports relevance, distance, rating, and price.
Pagination uses `page` and `page_size`; the response includes totals, category counts,
attributions, and provider availability.

Categories are tourist attractions, hidden places, the seven accommodation categories,
restaurants/cafes, local guides, and tours/experiences. PostGIS GiST indexes support
distance and boundary queries; GIN expression indexes support destination, place, and
stay text lookup.

## Provider contract and licensing

Adapters translate provider-native records to immutable normalized DTOs. Accommodation
providers receive dates, guests, rooms, type, price, rating, amenities, and geography in
`StaySearchRequest`. Map and weather protocols are separate from place and accommodation
protocols. Every new external adapter must declare a `ProviderPolicy` with explicit
cache and permanent-storage rights, TTL, and attribution requirements.

Restricted provider responses must remain request-scoped: do not write payloads to the
database and do not put them in Redis. Wishlists store only provider identifiers, never
the provider payload. Cacheable adapters must use a positive TTL. Each result carries
its attribution and source URL. Adapter exceptions are converted into
`provider_status.available=false`; curated LocalMate results continue to be returned.

## Adding a provider

1. Implement the relevant protocol (`PlacesProvider`, `StaysProvider`, `MapProvider`, or
   `WeatherProvider`) and map all categories to LocalMate enums.
2. Record the licence capabilities in `ProviderPolicy` and add contract tests for DTO
   shape, attribution, error handling, cache/storage policy, and expiry.
3. Add credentials only to settings/environment examples and select the adapter in its
   factory. Never log credentials or raw restricted payloads.
4. Verify deduplication against curated records and preserve provider attribution in
   list and map views.
