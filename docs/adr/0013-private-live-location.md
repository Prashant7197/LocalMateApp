# ADR 0013: Booking-scoped ephemeral live location

## Status

Accepted.

## Decision

Live-tour execution is a separate booking-scoped domain. Both booking participants explicitly consent, and authorization is re-evaluated on every operation. Raw points are temporary database records with per-row expiry; durable audits intentionally omit coordinates. Trusted-contact access uses only hashed, revocable, high-entropy tokens and is valid solely while the tour is active.

Location quality checks produce non-authoritative indicators rather than fraud conclusions. Mobile foreground and background permissions remain separate, and background collection uses the operating system's visible location service.

## Consequences

Live map reads require database authorization and cannot use public trip-sharing routes. Production deployments must schedule expired-point cleanup and monitor it. Realtime polling can later be replaced by the existing Redis/WebSocket infrastructure without changing the privacy boundary or persistence model.
