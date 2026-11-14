# Migration and deployment rollback

Back up and perform a restore rehearsal before destructive migrations. CI must run upgrade from the prior release and schema checks. Prefer expand/migrate/contract across separate releases. Deploy code compatible with both schemas, run migrations as a singleton job, then roll traffic.

For application failure, route traffic back to the previous color/image without downgrading an additive schema. For migration failure before commit, PostgreSQL transactional DDL rolls back. After commit, use the migration's tested downgrade only when it is demonstrably data-preserving; otherwise restore PITR to a new database and reconcile writes. Never run blind `alembic downgrade` against production.
