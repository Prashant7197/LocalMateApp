# ADR 0014: Verified reviews and transparent reputation

## Status

Accepted.

## Decision

Review eligibility derives only from completed booking or consultation ownership. Ratings and review text are independent of payment incentives. Operational reliability is reported separately and contributes through a published formula. Fraud checks produce explainable signals routed to people; they never automatically label an account fraudulent or suppress criticism.

Reports, moderation, responses, edits, and appeals use append-only audit events. A report alone cannot hide a review. Rejected content remains retained for audit and appeal rather than being hard-deleted.

## Consequences

Reputation queries currently calculate from source records for transparency and consistency. A rebuildable projection can be added when scale requires it. Moderation staff need documented training and quality review because final contextual judgments cannot be delegated safely to keyword rules.
