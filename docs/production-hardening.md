# Production hardening operations

## Secrets and encryption

Production configuration rejects development credentials, JWT keys shorter than 48 characters, missing field-encryption keys, and database transport below `require`. Inject secrets at runtime from a managed secret store; never bake them into images, manifests, CI logs, or `NEXT_PUBLIC_*`. Rotate JWT/provider/storage secrets using overlapping key/version procedures. Use TLS 1.2+ at ingress and providers, PostgreSQL `sslmode=verify-full`, Redis/RabbitMQ TLS and authentication, storage SSE-KMS, encrypted disks/backups, and a separate KMS key per environment. The configured field key is a readiness guard; domain-level envelope encryption of legacy sensitive columns remains required before real production data.

## Resilience

Redis-backed global limits fall back to a bounded per-process limiter. Places cache misses fall through to providers/local records. Provider mutations retain idempotency and must surface retryable failures rather than silently switching payment or call providers. Celery uses late acknowledgements, worker-loss rejection, startup reconnect, prefetch one, exponential jittered retries for maintenance, and a named dead-letter route. RabbitMQ production policy must bind dead-letter exchanges and quorum queues externally.

## Retention

Hourly maintenance expires sessions/tokens, removes old analytics and admin step-up sessions, and irreversibly pseudonymizes deletion-pending accounts after the grace period. Chat, location, safety evidence/case policies remain domain-specific. Legal holds must suspend deletion through an approved operational control. Object deletion reconciliation and backup expiry must be monitored.

## Provider outage rules

Never fail over financial authorization/capture to another provider mid-operation. Preserve idempotency and reconcile. Maps fall back to curated local records with degraded-results messaging. AI returns deterministic unavailability and never books/pays. Consultations preserve the scheduled record, offer reconnect/reschedule, and apply deterministic refund rules. Notifications retry, then dead-letter; in-app durable records remain the source of truth.
