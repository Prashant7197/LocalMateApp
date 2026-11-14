# Phase 16 hardening release evidence

Status: candidate, not approved for production.

This report is populated from local/CI evidence. Production readiness requires the external validations listed below.

## Implemented evidence

- Threat model and OWASP source/configuration review
- Production secret/configuration guards and documented managed-secret/KMS expectations
- Global request/body limiting with bounded Redis failure fallback
- OpenTelemetry OTLP, Prometheus RED metrics and Sentry hooks with PII disabled
- Scheduled retention and deletion-pseudonymization maintenance
- Celery late acknowledgements, worker-loss rejection, backoff and dead-letter routing contract
- Non-root containers, API healthcheck and Kubernetes restricted security contexts
- Rolling deployment, disruption budget and singleton migration job templates
- CI lint/type/test/build plus scheduled dependency, SAST, container and SBOM workflows
- Backup/PITR, rollback and disaster-recovery procedures
- k6 load profile, pg_stat_statements analysis query and Prometheus alerts
- Legal placeholders and mobile-store evidence checklist

## Release blockers / unvalidated controls

- The deployment workflow requires environment-protected `KUBECONFIG_B64` and an already-scanned immutable digest. No staging or production cluster was available or deployed during local validation.
- No managed secret store, KMS, TLS ingress, WAF/CDN, cloud IAM, PostgreSQL PITR, cross-region object replication or alert receiver was available for validation.
- No production-like load test, soak test, failover exercise, PITR restore drill, migration downgrade rehearsal, DAST, external penetration test, mobile binary scan or provider outage game day was performed.
- The field-encryption key is validated as configuration but legacy sensitive columns do not yet use envelope encryption.
- RabbitMQ quorum/dead-letter policies require broker-side deployment configuration.
- Evidence attachments require malware scanning before accepting untrusted production files.
- Privacy policy and terms are placeholders awaiting counsel approval; store checklists remain unsigned.

Therefore this repository must not be represented as production-ready solely from Phase 16 local evidence.

## Local validation results — 2026-08-06

- Ruff lint and format: passed (140 Python files formatted)
- mypy strict: passed (105 source files)
- pytest: 77 passed, 1 skipped (PostgreSQL concurrency test), one upstream Starlette/httpx deprecation warning
- Web/mobile ESLint and TypeScript: passed; JavaScript test runners completed with zero discovered tests
- Python `pip-audit`: no known vulnerabilities after upgrading pip and pytest; local package skipped because it is not published to PyPI
- npm audit: failed with 1 high and 10 moderate vulnerabilities in Expo 53 transitive build tooling; audit proposes an unvalidated breaking upgrade to Expo 57
- Trivy API image scan: zero fixed high/critical OS or Python vulnerabilities and no image secrets detected
- Docker builds: API, worker, beat and web succeeded; complete Compose stack healthy; Alembic `0015 (head)`
- Celery recurring safety/live-tour tasks executed successfully after cross-event-loop pool disposal fix
- Local k6 smoke: 88/88 checks, 0% failed requests, p95 22.98 ms at one VU for ten seconds; this is not a production load or stress test
- Representative booking query used `ix_bookings_status`; 0.103 ms on an empty/local dataset, so cardinality conclusions cannot be drawn
- PostgreSQL custom-format dump was readable by `pg_restore --list`; PITR and full restore were not exercised
- Redis outage: liveness remained available through the bounded fallback; readiness failed and recovered after Redis restart
