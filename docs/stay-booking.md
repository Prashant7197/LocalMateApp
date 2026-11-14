# Stay booking lifecycle

Phase 6A adds `/api/v1/stay-bookings`. Stay bookings use the Phase 5 nightly inventory
calendar and integer minor-unit price snapshots. They do not reuse guide booking tables.

## State model

```text
quote + active hold
  -> confirmed -> checked_in -> checked_out
  -> pending_owner -> confirmed
  -> pending_owner -> rejected

pending_owner | confirmed -> cancelled
confirmed -> no_show
```

Rejected, cancelled, checked-out, and no-show bookings are terminal. Property-owner
confirmation is selected per property. Pending owner requests expire after
`STAY_OWNER_CONFIRMATION_HOURS`; their inventory is released and history records an
automatic rejection.

Quotes expire after `STAY_HOLD_MINUTES`. Each quote stores immutable nightly prices,
subtotal, tax, platform fee, currency, dates, occupancy, and expiry. Confirmation stores
guest details and copies that snapshot into the booking. Later pricing changes cannot
alter an existing booking. Modifications atomically release old nights, lock and acquire
new nights, and replace the price snapshot; any failure rolls the whole request back.

## Capacity and failure recovery

Quote creation locks the inventory unit before calendar materialization. It locks every
night in `[check_in, check_out)`, verifies `available - reserved >= quantity`, increments
all nights, and creates hold rows in the same transaction. Confirmation deactivates the
hold without incrementing inventory a second time. Cancellation, rejection, modification,
and expiry decrement the same dates under row locks. Database constraints enforce unique
inventory/date rows and `0 <= reserved_quantity <= available_quantity`.

Celery Beat runs `stay_bookings.expire` every 30 seconds. The task uses `FOR UPDATE SKIP
LOCKED`, so retries and parallel workers are safe. A crash before commit rolls back both
inventory and lifecycle changes; a crash after commit is harmless because consumed holds
and terminal bookings are excluded on retry.

Every mutating local-booking command requires `Idempotency-Key`. The stored request hash
must match on replay; reusing a key with another payload returns a conflict. Status changes
append an actor, previous state, target state, reason, and timestamp to immutable history.

## Refunds

Refund commands accept an explicit minor-unit amount for partial refunds or omit it for
the complete remaining balance. The database prevents duplicate booking/idempotency-key
refunds and the service prevents cumulative refunds above the booking total. The current
local adapter records a successful refund; a production payment provider must replace
this with provider authorization, webhook reconciliation, and retryable pending/failed
states before real-money launch.

## External-provider limitations

Redirect bookings create an affiliate-click record and return the provider URL. LocalMate
does not hold inventory, quote a guaranteed price, confirm, modify, cancel, refund, or
verify guest acceptance for these bookings. Provider booking references may be stored
after authenticated attribution, but are informational and must not be treated as a local
booking. Provider URLs, campaign rules, reference callbacks, signatures, and data retention
must be allow-listed and reviewed against the provider contract before enabling an adapter.
