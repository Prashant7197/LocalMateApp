# ADR 0009: Durable messaging with Redis fan-out

## Status

Accepted

## Decision

Chat messages are committed to PostgreSQL before publication to a
conversation-scoped Redis channel. PostgreSQL is the source of truth; Redis is
the low-latency, multi-instance WebSocket fan-out layer. A client-generated
message ID is unique per sender, making reconnect retries idempotent.

Conversation membership is checked for every request and before a WebSocket is
accepted. Support and admin roles may read and moderate but may not impersonate
a member and send messages. Attachments remain private and use authorized,
short-lived signed URLs.

Notification intent is persisted in the transactional outbox. A worker expands
it according to user preferences into per-channel delivery records. Failures use
exponential retry and move to a dead-letter table after the attempt limit.

## Consequences

- Redis loss can delay live fan-out but cannot lose an accepted message.
- Clients recover after reconnect by paging durable history.
- Horizontal API instances require shared Redis.
- Retention redacts content while preserving minimal audit metadata.
