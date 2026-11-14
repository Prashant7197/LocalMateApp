# ADR 0003: Short-lived JWTs and rotating opaque refresh tokens

Status: Accepted (2026-08-04).

Use signed 15-minute JWT access tokens and random opaque refresh tokens. Persist only SHA-256 refresh-token hashes. Each rotation revokes the prior record and links a replacement; reuse of any rotated token revokes its complete family and emits an audit event. Device sessions can be individually or globally revoked. Password changes, suspension, and deletion requests revoke all active sessions.

This adds a database lookup only during refresh and explicit account-status checks during authenticated API calls, in exchange for immediate administrative revocation and reliable replay detection.
