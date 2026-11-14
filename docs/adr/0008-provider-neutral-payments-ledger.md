# ADR 0008: Provider-neutral payments and double-entry ledger

## Status

Accepted for Phase 7.

## Decision

LocalMate owns payment state, immutable multi-currency price snapshots, refunds, wallets, payouts, reconciliation and accounting. Provider adapters expose authorization, capture, refund, payout, retrieval and verified-webhook operations. Stripe is the first adapter; Razorpay has the same boundary but no configured implementation yet.

All monetary amounts use integer currency minor units. Conversion from booking `Decimal` values is explicit and currency-aware. Raw card and bank data never crosses the provider boundary; LocalMate stores only opaque provider IDs and safe display labels.

Every captured or refunded amount posts a balanced ledger transaction. PostgreSQL enforces positive entries, deferred debit/credit equality, and immutable ledger rows. Webhooks require signatures and are deduplicated by both provider event ID and provider event-type/object ID.

## Consequences

- Provider replacement does not rewrite booking, wallet or ledger rules.
- Partial refunds cannot exceed the remaining captured amount.
- Failed payouts restore the reserved wallet balance.
- Reconciliation reports mismatches without rewriting accounting history.
