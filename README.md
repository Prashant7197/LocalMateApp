# LocalMate AI

Phase 4 foundation for an AI-powered local-guide marketplace: secure identity, guide trust, provider-neutral maps and places, PostGIS discovery, saved collections, Next.js web, Expo mobile, and local infrastructure.

## Setup

1. Copy `.env.example` to `.env`.
2. Run `docker compose up --build -d`.
3. Open http://localhost:8000/docs and http://localhost:3000.
4. Check `/health/live` (process) and `/health/ready` (database).

Host development requires Python 3.12+ and Node 22+. Run `make install`, `make lint`, `make typecheck`, and `make test`.

## Identity API

Authentication is under `/api/v1/auth`; profile resources are under `/api/v1/profiles`. OpenAPI descriptions are available at `/docs`. Access tokens last 15 minutes by default. Refresh tokens rotate on every use; replay revokes the entire token family. Configure a strong `JWT_SECRET_KEY` outside development.

Registration and password-reset services issue one-time tokens without returning or logging them. Connect the notification module to an email provider before production rollout. Google and Apple provider abstractions are present, but credential exchange adapters require provider configuration.

## Guide verification

Guide onboarding is under `/api/v1/guides/onboarding`; approved public profiles are under `/api/v1/guides/{guide_id}`; support/admin review is under `/api/v1/admin/guide-verifications`. Documents are stored in the private MinIO bucket and exposed only through five-minute signed URLs to authorized reviewers. Create cities through the administration endpoint before applicants select them.

Applications move through `draft`, `submitted`, `under_review`, `approved`, `rejected`, and `suspended`. Drafts and rejected applications are editable; rejected guides can correct and resubmit. Only approved profiles are public. Set `VERIFICATION_PROVIDER` to a configured adapter; local development uses the manual provider.

## Maps and places

Discovery is available at `/api/v1/places/search`, with nearby, bounding-box, text, category, and hidden-gem filters. LocalMate-curated records include details, media attribution, and opening hours. External results remain transient; saved external places retain only provider and provider place ID. Configure `MAPS_PROVIDER` as `local`, `google`, or `mapbox` and provide the corresponding server-side credential.

The web route `/discover` and mobile route `/discover` request location only after user action. Permission denial, unavailable sensors, and provider failure fall back to destination/text discovery. Provider attribution returned by the API must remain visible in every consuming interface.

## Phase 5: experiences and availability

Approved guides can publish private, food, heritage, shopping, photography, religious, nightlife and custom tours, plus remote consultations. Draft and scheduling endpoints are under `/api/v1/guide/experiences` and `/api/v1/guide/availability`; traveller search is at `/api/v1/experiences`; resolved slots are at `/api/v1/guides/{guide_id}/availability`.

Search supports destination, date, language, speciality, price, rating and availability. Weekly times use the guide's IANA time zone. DST-gap times are rejected, date exceptions override recurring rules, and UTC holds enforce buffer and conflict detection. See [ADR 0006](docs/adr/0006-wall-clock-availability.md).

## Phase 6: booking engine

Booking quotes and mutations are under `/api/v1/bookings`. Every POST requires an `Idempotency-Key` header of at least eight characters. Quotes expire after `BOOKING_QUOTE_MINUTES`; non-instant requests expire after `BOOKING_REQUEST_HOURS`. Run the `bookings.expire_requests` Celery task periodically in production.

PostgreSQL advisory transaction locks and a partial GiST exclusion constraint prevent overlapping active quotes, requests, confirmed bookings, and reschedule proposals. Status history and notification-outbox events are committed atomically. See [ADR 0007](docs/adr/0007-booking-concurrency-and-idempotency.md).

Run the real concurrency test with:

```sh
RUN_POSTGRES_INTEGRATION=1 pytest tests/test_booking_postgres_concurrency.py
```

## Phase 7: payments and guide payouts

Set `PAYMENT_PROVIDER=stripe`, `STRIPE_SECRET_KEY`, and `STRIPE_WEBHOOK_SECRET` to enable Stripe manual authorization and capture. Local development uses a deterministic provider. Razorpay retains an adapter boundary and fails closed until implemented.

Payment mutations are under `/api/v1/payments` and require `Idempotency-Key`; Stripe webhooks use `/api/v1/payments/webhooks/stripe`. Finance controls are under `/api/v1/admin/finance`. Schedule `payments.process_due_payouts` with Celery Beat. LocalMate stores integer minor units and opaque provider references only—never raw card or bank data. See [ADR 0008](docs/adr/0008-provider-neutral-payments-ledger.md).

## Phase 8: secure communication and notifications

Authenticated chat endpoints are under `/api/v1/chat`; realtime connections use
`/api/v1/chat/ws/{conversation_id}?token={access_token}`. Clients supply a stable
`client_message_id` and recover after disconnect by paging durable history.
Messages are stored before Redis fan-out, contact details are masked, and private
attachments require a newly authorized short-lived signed URL.

Notification preferences and push-device registration are under
`/api/v1/notifications`. Celery expands transactional outbox events into in-app,
push, email, and SMS deliveries, retries failures with backoff, and moves
exhausted deliveries to the dead-letter table. Schedule `notifications.dispatch`
and `chat.enforce_retention` with Celery Beat. See
[ADR 0009](docs/adr/0009-durable-realtime-messaging.md).

## Phase 9: instant and scheduled consultations

Consultation discovery, requests, guide presence, history, secure joins, ratings,
and abuse reports are under `/api/v1/consultations`. Local development uses the
fake managed-room provider; production adapters for Twilio, Agora, or Daily must
implement the same provider boundary and webhook verification contract. Schedule
`consultations.maintain` at least every 30 seconds to expire unanswered requests
and terminate rooms at their server-authoritative deadline.

Web and Expo call surfaces are available at `/consultations`. Participant room
tokens are short lived and never stored. Calls are not recorded. Guide profile
pricing is authoritative and calculated using integer minor units. See
[ADR 0010](docs/adr/0010-managed-consultation-rooms.md).

## Phase 10: AI travel assistant

The authenticated assistant API is under `/api/v1/ai`. Create a structured plan
with `POST /ai/itineraries` or stream it with `/ai/itineraries/stream`; continue
the multilingual conversation and regenerate days or individual items through
the conversation endpoints. Responses cite published LocalMate places and
available experiences backed by approved guides.

Local development uses `AI_PROVIDER=fake`. Token limits and per-request/daily
cost ceilings are configured with the `AI_*` environment variables. AI usage is
persisted for latency, token, cost, provider, model, success, and error analysis.
Suggested actions always require confirmation and only return deterministic API
handoffs; the assistant never writes bookings or payments. Evaluation cases are
in `apps/api/tests/evaluations/ai_travel_assistant.jsonl`. See
[ADR 0011](docs/adr/0011-retrieval-grounded-ai-assistant.md).
