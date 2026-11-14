# Live location privacy and retention

LocalMate live location is private by design. It is never listed, indexed, attached to public trip links, or returned through place discovery. Only the traveller and guide on the confirmed booking can create, consent to, update, or view its location session. A trusted contact can view an active tour only through a high-entropy, time-limited bearer link created by a participant; that link is independently revocable and expires automatically.

## Consent and lifecycle

- Traveller and guide consent are recorded separately. The tour cannot start until both are present.
- Withdrawing consent removes that participant's stored points and prevents an active session from continuing to accept updates.
- Sessions are bounded by the booking end plus a short grace period and the configured maximum session duration, whichever is earlier.
- Completion, cancellation, no-show, or booking completion expires access. Tour completion also revokes every trusted-contact link.
- Mobile background permission is requested separately and only when the participant enables background sharing. The operating-system indicator/notification remains visible while background sharing runs.

## Data minimization and deletion

Location points contain coordinates, accuracy, client/server timestamps, a background flag, and cautious signal-quality indicators. They expire at the session expiry or `LOCATION_RETENTION_HOURS` (default 24 hours), whichever is earlier. `purge_expired` is the application cleanup boundary and should be run by the worker scheduler in production. Immutable access audits retain actions and identifiers, not coordinates.

## Spoofing indicators

The service may flag low reported accuracy, stale device time, or movement speed that appears implausible. These are diagnostic indicators only. GPS errors, tunnels, clock drift, and operating-system behavior can produce false positives; LocalMate does not claim perfect spoofing detection and must not automatically penalize a user from these indicators alone.

## Operational requirements

Use TLS everywhere, keep API logs free of request bodies for location endpoints, restrict database/operator access, configure retention cleanup monitoring, and treat trusted-contact URLs as secrets. Incident response should revoke active shares and expire the session before investigating audit records.
