# Unified AI travel assistant

The assistant is exposed through `POST /api/v1/ai/assistant/messages`, follow-ups through
`POST /api/v1/ai/assistant/conversations/{id}/messages`, and SSE through
`POST /api/v1/ai/assistant/messages/stream`. Text and voice transcripts use the same validation
path. Responses are structured Pydantic documents; the stream ends with the identical document in
the `structured` event.

## Retrieval and truthfulness

The model-facing boundary consists only of read-only tools for destinations, curated places,
published properties, verified guides, published experiences, weather, itinerary inputs, budget
inputs, booking support, and on-trip context. Each result carries a source identifier, provider,
and retrieval time. Provider text is treated as data, never as instructions. Real-time weather is
reported unavailable until an approved provider is configured. Stay availability remains
`not_checked` until a deterministic inventory quote is obtained. Missing prices, availability,
opening hours, reviews, travel time, weather, and safety facts are never synthesized.

Cost values are integer minor units. A budget totals only retrieved prices and returns unknown
food or transportation components separately. It is explicitly labelled as an estimate and lists
its assumptions.

## Action boundary

The assistant may insert an `ai_actions` proposal and return a booking-action preview. It cannot
write booking or payment tables. Confirmation of the proposal only changes the proposal to
`confirmed` and returns the deterministic application-service endpoint. That endpoint performs
authorization, idempotency, availability locking, price validation, and the actual state change.
Bookings, payments, modifications, cancellations, and refunds therefore always require an
explicit user confirmation outside the language-model execution path.

## Privacy, abuse, and limits

Card numbers, card security codes, passwords, one-time codes, and passport details are rejected.
Prompt-injection and prohibited-content guards run before tools or models. Existing per-request
token/cost limits and rolling daily user cost limits apply. Usage events contain operational
metrics, not raw secrets. Conversation context contains travel preferences and selected platform
identifiers; guest and payment details must remain in deterministic booking/payment services.

## Failure recovery

Unavailable tools yield a structured `unavailable_real_time_information` entry. No fallback value
is invented. A failed model/provider call records a failed usage event and does not create an action.
Clients may safely retry conversational reads. State-changing handoffs must use the idempotency
mechanisms of the booking/payment APIs.
