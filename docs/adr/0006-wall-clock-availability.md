# ADR 0006: Wall-clock recurring availability

## Status

Accepted for Phase 5.

## Decision

Weekly rules and date exceptions are stored as local dates/times with an IANA time-zone identifier. Candidate slots are resolved with Python `zoneinfo`, converted to UTC for notice, hold, and buffer conflict checks, and returned as offset-aware timestamps.

Invalid local times in daylight-saving gaps are rejected. Repeated fall-back times use fold zero unless a future booking flow explicitly asks the guide to choose the second occurrence. Availability holds are UTC intervals so Phase 6 bookings can create them transactionally.

## Consequences

- A guide's 09:00 recurring rule stays at 09:00 through daylight-saving changes.
- Search uses weekday and exception prefilters; slot generation makes the authoritative decision.
- Clients retain returned offsets rather than reconstructing timestamps from display text.
