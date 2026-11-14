# ADR 0007: Booking concurrency and idempotency

## Status

Accepted for Phase 6.

## Decision

Every quote, pending request, confirmed booking, and proposed reschedule owns an active UTC schedule block. PostgreSQL `btree_gist` supplies a partial exclusion constraint preventing overlapping `tstzrange` values for the same guide. Application transactions additionally acquire `pg_advisory_xact_lock(hashtext(guide_id))` to establish deterministic lock ordering; the database constraint remains the final correctness boundary.

Mutations require an `Idempotency-Key`. Keys are scoped by actor and operation and stored with a canonical request hash and resulting resource ID in the same transaction. Exact retries replay the resource; reuse with different input is rejected.

Rescheduling holds both the original and proposed ranges. Acceptance atomically swaps the schedule blocks. Rejection or expiration releases only the proposal and restores the confirmed state.

Booking changes append status history and notification-outbox rows transactionally. Delivery workers may retry outbox events independently.

## Consequences

- At most one concurrent overlapping hold can commit for a guide.
- Terminal cancellation/rejection states release inventory immediately.
- Time input must be offset-aware and accompanied by an IANA time zone.
- Quote and request expiry can be processed lazily and by concurrent Celery workers using row locks with `SKIP LOCKED`.
