# Reviews, moderation, and reputation policy

Reviews document a traveller's experience after a completed booking or consultation. LocalMate does not sell positive reviews, condition compensation on a rating, or remove legitimate criticism merely because it is negative. Reports create a manual moderation case and do not automatically hide content.

## Verification and editing

Every review is linked to exactly one completed service and receives either `Verified completed booking` or `Verified completed consultation`. Only the traveller on that service may review it, once. Reviews can be edited for `REVIEW_EDIT_WINDOW_DAYS` (default 14); every state-changing action is appended to the moderation audit log.

## Ratings and reputation

Knowledge, communication, punctuality, and safety each use a 1–5 scale and have equal weight within the rating component. The published reputation score is:

`70% × Bayesian-adjusted category average + 15% × (5 × response rate) + 15% × (5 × non-cancellation rate)`

The Bayesian adjustment uses a 4.0 prior with weight 5 so one early review cannot dominate. Response rate is decided bookings divided by all guide bookings. Cancellation rate is guide cancellations divided by all guide bookings. API responses publish the score, category averages, counts, both operational rates, and the formula string.

## Moderation and appeals

Automated screening sends possible personal data, threats, promotional links, or repetitive spam to `under_review`; it does not make a final fraud finding. Duplicate text, shared-network accounts, unusual review concentration, and refunded/failed payment history are signals for human review only. Reviewers and affected guides can appeal. Admin/support decisions require a reason and are permanently audited.

Moderators may reject content only for documented policy violations such as threats, harassment, exposed personal data, impersonation, or spam—not because a rating is low, a guide disputes an opinion, or a payment/refund disagreement exists.
