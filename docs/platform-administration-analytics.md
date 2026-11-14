# Platform administration and analytics

Phase 15 adds a governance boundary over existing domain services. It does not bypass booking, payment, verification, moderation, or safety state machines.

## Access model

`admin` users receive platform scopes; `support` users receive only support, safety, and moderation scopes by default. Explicit grants are stored in `admin_grants`. Routes independently enforce domain scopes. Sensitive changes and CSV exports additionally require `X-Step-Up-Token`, issued after password verification and valid for ten minutes.

Every mutation requires a reason of at least ten characters. `admin_audit_events` is append-only and records actor, action, resource, reason, timestamp, and non-secret metadata. Never update or delete these records through application APIs.

## Dashboards and privacy

`GET /api/v1/admin/resources/{resource}` supports page/page-size pagination across users, guides, verification-related guide state, experiences, places, bookings, consultations, finance, moderation, safety, support, destinations, and feature flags. Projections deliberately exclude email, phone, address, message bodies, password/token data, private document keys, participant data, payout account identifiers, and provider payloads.

CSV export is capped at 1,000 privacy-safe rows, requires export scope, step-up authentication, and a reason, uses `Cache-Control: no-store`, and is audited. Larger or personal-data exports require a separately reviewed data-governance workflow.

## Analytics taxonomy

Accepted events are `search`, `booking_started`, `booking_completed`, `guide_accepted`, `booking_cancelled`, `consultation_completed`, `consultation_failed`, `retention_active`, and `revenue_captured`. Events have caller-generated IDs for deduplication. Properties reject common personal-data keys and are capped in size. Revenue truth remains the payments ledger; event revenue is funnel telemetry only.

Dashboard rates are search-to-book, guide acceptance, cancellation, and consultation success. Retention is represented by active-return events. Currency values remain integer minor units and are never combined across currencies.

## Operations

1. Assign only the minimum scope required for the agent's queue.
2. Require the operator to re-enter their password before configuration, account-status, permission, availability, or export actions.
3. Require a ticket/change/case reference in the reason.
4. Review audit events and anomalous export volume regularly.
5. Revoke an operator's normal account role to immediately remove access; short-lived step-up sessions cannot grant a missing scope.

Feature flags control rollout percentage but application consumers must integrate each flag at an explicit deterministic decision point. Destination availability is administrative configuration; booking/consultation creation services should consult it before launch enforcement is enabled.
