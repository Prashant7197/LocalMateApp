# ADR 0016: Administration governance boundary

Status: accepted

Administration is a policy and projection layer over domain modules. It owns scoped grants, step-up sessions, feature flags, destination availability, audit events, and analytics events. Domain records remain owned by their modules. This avoids a privileged “god service” and preserves domain invariants. Admin list projections minimize personal data; sensitive operations require scope, recent authentication, reason, and immutable audit evidence.
