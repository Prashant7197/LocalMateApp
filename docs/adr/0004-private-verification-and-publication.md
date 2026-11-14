# ADR 0004: Private guide verification and approval-gated publication

Status: Accepted (2026-08-04).

Store verification documents in a private S3-compatible bucket; production bucket policy must enable encryption at rest. Persist only object keys and metadata. Support/admin reviewers obtain signed GET URLs with a configurable five-minute lifetime. Keep provider submission behind a `VerificationProvider` protocol; manual review is the default adapter.

Guide profiles are public only in the approved state. Rejected profiles return to an editable/resubmittable path, while suspended profiles remain private. Every transition and administrative action appends to separate audit tables protected from update and deletion by PostgreSQL triggers.
