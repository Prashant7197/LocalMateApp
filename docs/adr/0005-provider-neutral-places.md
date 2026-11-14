# ADR 0005: Separate curated place data from provider content

Status: Accepted (2026-08-04).

Use a provider-neutral `PlacesProvider` interface and common transient result schema. Persist LocalMate-owned curated data independently. For external places, persist only provider identifiers unless a separately configured license explicitly permits more. Never automatically promote a provider response into the curated catalog.

Google Places caching is disabled because standard policy generally restricts storage while exempting place IDs. Mapbox Search Box caching is disabled because its results are temporary-use only. A future Mapbox permanent-geocoding adapter may opt into caching only when the account and request are configured for permanent storage. Every provider result carries attribution through the API to the UI.

References:

- https://developers.google.com/maps/documentation/places/web-service/policies
- https://docs.mapbox.com/api/search/search-box/
- https://docs.mapbox.com/api/search/geocoding/
- https://docs.mapbox.com/help/dive-deeper/attribution/
