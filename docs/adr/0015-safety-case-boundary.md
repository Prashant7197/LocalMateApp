# ADR 0015: Restricted safety case boundary

## Status

Accepted.

## Decision

SOS, missed check-ins, incidents, support tickets, active-trip alerts, and booking disputes share a restricted case aggregate with explicit escalation, evidence, notes, and append-only audit events. Emergency information is advisory and LocalMate never represents itself as a dispatch provider. Refund outputs are recommendations only and cannot mutate the payment ledger.

Evidence remains in private object storage. Only support/admin routes issue short-lived access URLs, and access is logged. Automated timers may open and prioritize cases but cannot claim an emergency diagnosis or external-response outcome.

## Consequences

Safety workflows are operationally consistent and auditable. Support staffing, jurisdiction-specific emergency-number review, notification-provider delivery, and retention/legal-hold procedures remain required operational controls.
