# Customer frontend implementation status

## Verified foundation

LocalMate is a modular FastAPI marketplace with a Next.js customer/admin web app and an Expo mobile
app. The API contains identity, traveller profiles, curated/provider-neutral discovery, experiences,
accommodation marketplace, trips, bookings, payments, safety, and a retrieval-grounded AI assistant.
The database migrations currently reach `0019`.

The customer web app now has a shared responsive shell, public landing page, discovery and stays
surfaces, authentication screens, account preferences, trip planner, local place details, and an
authenticated AI assistant interface. Existing guide, owner, and administration routes remain
available and unchanged.

## Integrated API contracts

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `GET /search`, `GET /places/{place_id}`
- `GET /properties/search`, `GET /properties/compare`, `POST /properties/{property_id}/save`
- `GET` and `PUT /profiles/me`
- `POST /ai/assistant/messages`
- Trip APIs already used by the existing planner under `/trips`

Authentication uses the API-issued access token in session storage and the refresh token in local
storage. The customer shell clears local credentials after a 401 and directs the traveller to sign
in. Registration requires email verification before backend login; local development verification
messages appear in Mailpit.

## Honest capability boundaries

- The API does not currently expose a public destination-detail route or a property-detail/inventory
  route. Discovery cards link to local place detail when the result is a LocalMate record; external
  records retain provider links and attribution.
- Stay cards expose real search, saved-property, and comparison functions. They do not claim that a
  room can be booked because inventory-unit selection and quote inputs require a dedicated property
  detail contract.
- The AI interface sends messages only to the real assistant API and renders sources, estimates,
  follow-up questions, and unavailable real-time information returned by it.
- The map remains an accessible provider-neutral result visualisation. A licensed map rendering
  client must be selected before replacing it with an interactive map SDK.

## Verification

On November 4, 2026:

- `npm run lint --workspace @localmate/web` passed.
- `npm run typecheck --workspace @localmate/web` passed.
- `npm run build --workspace @localmate/web` passed and generated all 23 routes.
- The web test command completed; the current web workspace has no test cases.
- Focused API tests were not rerun because Docker Desktop was stopped on the host. The next API
  rebuild should include the exact-destination assistant resolution added in the same change.

## Next priorities

1. Add public destination and property detail/read APIs, including media and quote-safe availability
   projections.
2. Add a client map provider only after selecting its licensing and attribution model.
3. Add browser tests for registration, login, discovery, assistant follow-ups, and session expiry.
4. Run the API suite after starting Docker Desktop and rebuild the API/worker images.
