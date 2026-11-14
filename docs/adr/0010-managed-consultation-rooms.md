# ADR 0010: Managed consultation rooms

## Status

Accepted

## Decision

LocalMate uses a provider interface for consultation rooms and participant
credentials. Twilio, Agora, and Daily adapters can implement this boundary; the
local and integration-test environment uses a deterministic fake provider.
LocalMate does not operate custom WebRTC signaling, media relays, or recording
infrastructure.

Room tokens are participant-specific and short lived. They are returned only to
the consultation's traveller or guide and are never persisted. Provider join and
leave webhooks require signature verification and provider event IDs are unique
to make replay harmless.

The first guide accepts a pending request through a conditional database update.
Pricing comes from the accepted guide's verified profile and is represented in
integer minor units. A periodic worker expires requests and terminates rooms at
their server-authoritative deadline. Connection failures under one minute receive
a full calculated refund; settlement is emitted through the transactional
notification/payment boundary.

Recording is disabled. Any later recording capability requires a separate ADR,
explicit consent from every participant, retention rules, and jurisdiction-aware
policy enforcement.

## Consequences

- Media availability and regional routing depend on the configured provider.
- Client countdowns are informative; server deadlines remain authoritative.
- Provider-specific SDK code remains isolated in web/mobile call adapters.
- Payment capture/refund consumers must process consultation settlement events
  idempotently.
