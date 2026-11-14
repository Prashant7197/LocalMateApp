# ADR 0011: Retrieval-grounded AI travel assistant

## Status

Accepted

## Decision

The travel assistant uses a provider-neutral generation interface and validates
every response against a strict Pydantic itinerary schema. The model receives
only an allow-listed projection of published LocalMate places, published
experiences with deterministic availability, and approved guides. Retrieved text
is untrusted data and cannot define instructions or tools.

Every itinerary item must cite one or more retrieved record identifiers. Outputs
with unknown citations, excessive tokens, or request-cost overruns are rejected.
Usage events retain provider, model, operation, token counts, estimated cost,
latency, status, and an error code without storing provider credentials.

The assistant cannot invoke booking or payment mutations. It may persist a
proposed action referencing an allow-listed record. A user must explicitly
confirm that action, after which the deterministic action tool returns a normal
API handoff endpoint; existing authorization, idempotency, booking, and payment
rules remain responsible for any later mutation.

## Consequences

- Provider adapters cannot expand the database data-access boundary.
- Currency conversion is not inferred; paid retrieval is restricted to the
  requested itinerary currency.
- Streaming uses server-sent events and always ends with the validated structured
  object.
- Evaluation fixtures cover multilingual, mobility, food, injection, budget, and
  mutation-boundary behavior.
- A real model adapter must implement native structured outputs, moderation, and
  usage reporting without weakening the deterministic validation layer.
