# LocalMate AI threat model

Reviewed: 2026-08-06. Method: STRIDE across trust boundaries.

## Assets and boundaries

Critical assets are credentials and sessions, identity/verification documents, location and safety evidence, conversations, booking state, payment ledger, provider credentials, admin capabilities, and AI retrieval context. Trust boundaries exist at web/mobile to API, API to PostgreSQL/Redis/RabbitMQ/object storage, worker queues, third-party providers, admin interfaces, and CI/CD to runtime.

| Threat                 | Example                               | Existing/Phase 16 control                                                                         | Residual risk                                                     |
| ---------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Spoofing               | Stolen access or admin session        | short JWT lifetime, rotated refresh tokens, reuse detection, admin step-up                        | compromised endpoint remains possible; add phishing-resistant MFA |
| Tampering              | booking/payment transition alteration | state machines, idempotency, DB constraints, double-entry ledger, immutable audit events          | privileged database access                                        |
| Repudiation            | admin denies mutation                 | correlation IDs, reason-required append-only audits, security and safety logs                     | logs need external immutable archive                              |
| Information disclosure | document/location/chat leakage        | ownership checks, private storage, signed URLs, retention, response projections, no-store headers | cloud KMS and storage-policy validation required                  |
| Denial of service      | request floods/provider stalls        | body limits, global/domain limits, timeouts, worker backoff, bounded Redis fallback               | volumetric protection requires edge WAF/CDN                       |
| Elevation of privilege | support accesses finance              | scoped grants, route RBAC, step-up for sensitive actions                                          | formal quarterly access review required                           |
| Supply chain           | malicious dependency/image            | pinned ranges, Dependabot, pip/npm audit, CodeQL, Trivy, SBOM artifact                            | scan policy needs organization enforcement                        |
| Prompt injection       | tool/action manipulation              | structured outputs, source boundaries, deterministic confirmed tools                              | model/provider behavior remains probabilistic                     |

Abuse cases include fake guides, payment/refund fraud, review manipulation, scraping, spam, location stalking, malicious evidence, webhook replay, and mass exports. Controls are documented in the corresponding domain ADRs and tests. Evidence upload still needs production malware scanning.
