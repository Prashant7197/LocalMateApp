# OWASP API and web review

Assessment date: 2026-08-06. This is a source/configuration review, not an independent penetration test.

API Top 10 coverage: object and function authorization use ownership/RBAC tests; authentication uses Argon2, verified JWT claims and rotating refresh sessions; property exposure uses explicit Pydantic schemas and admin projections; resource consumption has body/global/domain limits; sensitive flows are state-machine and idempotency protected; SSRF exposure is constrained to configured providers; inventory is versioned under `/api/v1`; provider webhooks use signatures/replay controls; structured audit/metrics/Sentry/OTel hooks provide visibility.

Web controls include no-sniff, deny framing, no-referrer, restrictive API CSP, permissions policy, protected navigation, no token logging, and production container non-root execution. The browser client currently stores access tokens in session storage; an HttpOnly, Secure, SameSite cookie/BFF design would further reduce XSS token theft.

Open items requiring external validation: DAST, mobile binary testing, WAF rules, TLS/HSTS at ingress, CSP for rendered web pages, cloud IAM/KMS, object-store policies, malware scanning, privacy/legal approval, and third-party penetration testing.
