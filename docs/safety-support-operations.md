# Safety and support operations

> LocalMate AI is not an emergency-response provider. It cannot directly dispatch police, fire, ambulance, or medical personnel. If anyone is in immediate danger, users and agents must contact the official local emergency services for the current location.

## Escalation levels

- `level_1`: ordinary support request or low-risk booking question.
- `level_2`: repeated service failure, unresolved dispute, or moderate welfare concern.
- `level_3`: active-trip alert, missed safety check-in, credible harassment, or significant financial dispute.
- `level_4`: SOS, immediate threat allegation, serious injury allegation, missing participant, or another time-critical risk.

Levels prioritize human handling; they do not indicate that emergency services have been dispatched. Agents should show the locally configured emergency-number information, encourage the user to call directly, preserve evidence, and document every action.

## SOS simulation runbook

1. Confirm the requester is a participant in the referenced booking.
2. Create an SOS case at level 4 and show the non-dispatch disclaimer plus local emergency numbers.
3. Notify booking participants through configured LocalMate channels. Trusted contacts are shown as available contacts; sending external SMS/email requires a formally configured notification provider.
4. Open the safety dashboard, assign an agent, and record an internal note.
5. Access evidence only when necessary; each signed URL access is audited.
6. Resolve or close only after documenting user contact, external actions reported by the user, and follow-up steps.

## Disputes and refunds

Safety/support agents make `none`, `partial`, `full`, or `manual_review` recommendations. This workflow never mutates payment or ledger records. An authorized finance workflow must independently validate and execute any refund.

## Check-in simulation

Create a check-in inside a confirmed booking, advance its due time, and run `safety.maintain`. The timer becomes `missed`, a level-3 case is created, participants receive queued notifications, and the audit log records the workflow. Celery Beat schedules this maintenance every minute.
