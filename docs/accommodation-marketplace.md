# Accommodation marketplace

Phase 5A introduces the `accommodations` domain and keeps accommodation reservations
separate from guide/experience bookings. Public endpoints are under `/properties` and
`/property-reservations`; authenticated owner operations are under
`/owner/accommodations`; moderation is under `/admin/accommodations`.

## Categories and inventory

`accommodation_categories` is data-driven. Migration 0017 seeds hotels, hostels,
homestays, guest houses, resorts, apartments, villas, farm stays, campsites, glamping,
tree houses, and houseboats. Administrators can add future rows without a schema or enum
change. Sellable inventory is classified as room, bed, tent, cottage, or whole property.
Each inventory type records physical quantity, adult/child capacity, beds, and amenities.

Recurring weekday quantities provide the default calendar. Date rows override recurring
availability and can close a night. A stay consumes each date in `[check_in, check_out)`.
The checkout date is never reserved.

## Pricing and money

Pricing rules support nightly, weekend, seasonal, and promotional kinds. Applicable
rules are ordered by explicit priority. Taxes and platform/property fees are fixed
`NUMERIC(12,2)` amounts or integer basis points. Pydantic schemas use `Decimal`, database
models use `Numeric`, and service calculations quantize to two decimal places. Floats
must never be introduced into quotes, fees, reservations, or persistence.

## Concurrency and overbooking

Reservation creation runs in the request transaction. It locks the inventory unit with
`SELECT ... FOR UPDATE`, which serializes first-time calendar materialization, then locks
every occupied night. It validates occupancy and `available - reserved >= requested`,
calculates the immutable monetary totals, increments all nights, and inserts the
reservation before commit. The calendar has a unique `(inventory_unit_id, stay_date)`
key and a database check enforcing `0 <= reserved_quantity <= available_quantity`.
Failures roll back every nightly increment and the reservation together.

Run `RUN_POSTGRES_INTEGRATION=1 pytest tests/test_accommodation_postgres_concurrency.py`
against PostgreSQL to exercise concurrent capacity contention.

## Verification and provider data

Owners onboard and submit their legal/business profile. Properties remain drafts until
submitted and approved. Admin actions are role-protected and create property moderation
records. External mappings store only provider and property identifiers plus sync state;
provider payload storage remains governed by the Phase 4 provider licence policy.
