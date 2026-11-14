# ADR 0012: Private, versioned collaborative trips

## Status

Accepted.

## Decision

Trips are private owner resources with explicit editor/viewer participants. Every itinerary mutation uses an optimistic `expected_version`, increments the trip version, and stores an immutable JSON snapshot. Collaborative changes create notification outbox events. Invitations and read-only shares use random bearer tokens whose SHA-256 hashes alone are stored; share links expire and can be revoked immediately.

Trip items may reference curated places, approved guides, published experiences, and traveller-owned bookings. A booking reference stores its confirmed schedule as a snapshot. Dragging or editing an itinerary item changes only the trip item: the booking aggregate is never written. The API reports a schedule mismatch so clients can show that the confirmed booking remains unchanged.

Offline clients cache the authorized read model. Calendar and PDF exports use the same authorization policy; holders of an active read-only share token can access scoped exports.

## Consequences

Optimistic conflicts are visible and must be refreshed instead of silently overwriting collaborator work. Version snapshots cost storage but provide reliable history. Share tokens must be treated as secrets, and revocation is checked on every shared request.
