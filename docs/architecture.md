# Architecture

LocalMate AI starts as a modular monolith: one API and database, with capability-aligned source boundaries. FastAPI exposes `/api/v1`; SQLAlchemy async sessions and Alembic manage PostgreSQL/PostGIS; Celery uses RabbitMQ and Redis; Next.js and Expo are API clients.

Modules own identity, profiles, guides, places, experiences, availability, bookings, consultations, chat, AI, payments, reviews, notifications, safety, support, and administration. Cross-module calls must use public application interfaces, not persistence internals.

Configuration is environment-driven, logs are JSON, responses carry `X-Correlation-ID`, liveness is dependency-free, and readiness checks PostgreSQL.

## Identity and authorization

Identity owns users, roles, OAuth identities, one-time tokens, refresh-token sessions, and append-only security audit events. Argon2id hashes passwords. JWT access tokens are short-lived; opaque refresh tokens are stored only as SHA-256 hashes, rotated on every use, and grouped into families for replay containment. Account status is loaded from PostgreSQL on authenticated requests so suspension and deletion requests immediately prevent access.

RBAC dependencies authorize traveller, guide applicant, guide, support, and admin roles. Ownership checks combine the authenticated principal with explicit support/admin overrides. Profiles owns traveller preferences and guide applications; it references identity principals only by user ID.

## Guide trust boundary

Guides owns onboarding profiles, hourly pricing, ISO currencies, city associations, PostGIS polygon service areas, private verification-document metadata, review decisions, and publication state. Object bytes remain in a private S3-compatible bucket. Database records contain unpredictable object keys; authorized reviewers receive short-lived signed GET URLs and public guide photos use the same expiry mechanism.

The verification workflow is an explicit state machine. Applicant writes are accepted only for drafts and rejected submissions. Support/admin reviewers claim submitted applications before deciding them. Approval grants the guide role and enables the public projection; rejection enables correction and resubmission; suspension immediately removes publication. PostgreSQL triggers reject updates and deletes against verification and admin audit tables.

## Maps and places boundary

Places owns LocalMate-curated destinations, categories, place details, PostGIS points, media, opening hours, hidden-gem decisions, user collections, and saved references. GIST indexes support nearby and viewport queries; a GIN text index supports discovery. Provider adapters emit a common transient result containing required attribution and source links.

Provider results never become LocalMate place rows automatically. Google and Mapbox Search Box adapters disable cross-request caching because their standard results are storage-restricted. Redis caching is enabled only when an adapter explicitly declares it permissible. Deduplication compares normalized names and 75-metre proximity in memory. Administrative curation is the only path that creates durable descriptive place data.

## Experiences and availability boundary

Experiences owns guide-authored service content, pricing, publication, media, and traveller discovery. Availability owns recurring wall-clock rules, date exceptions, scheduling policy, and UTC conflict holds. Experiences reference approved guide profiles and curated destinations without mutating either domain.

Discovery performs indexed destination, price, rating, language, speciality, and calendar prefiltering. Slot generation is authoritative because it additionally applies time-zone transitions, minimum notice, maximum advance booking, buffer time, exceptions, and holds.

## Booking consistency boundary

Bookings owns quotes, requests, participant snapshots, status history, reschedule proposals, idempotency records, and booking schedule blocks. All scheduling timestamps are offset-aware and stored as PostgreSQL `timestamptz`; the originating IANA zone is retained for display and future rescheduling.

A guide-scoped advisory transaction lock orders competing mutations. A partial GiST exclusion constraint over active `tstzrange` blocks is the final overlap guard. Quotes, requests, confirmed bookings, and reschedule proposals all reserve inventory. Status changes and notification-outbox events commit in the same transaction.

## Payment and accounting boundary

Payments owns authorization/capture state, immutable price and fee snapshots, provider references, refund totals, per-currency guide wallets, payout scheduling, webhook receipts, reconciliation runs and the double-entry ledger. Stripe and future Razorpay integrations implement a narrow adapter protocol; no card or bank credentials are persisted.

Integer minor units are used throughout payment storage and accounting. Ledger rows are append-only, and a deferred PostgreSQL constraint trigger rejects transactions whose debits and credits do not balance. Provider webhooks are signature-checked before parsing and deduplicated before state changes.
