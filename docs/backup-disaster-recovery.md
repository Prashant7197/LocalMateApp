# Backup, PITR and disaster recovery

Target objectives (subject to business approval): RPO 15 minutes, RTO 4 hours for core booking/payment data. These targets are not validated in production.

Enable managed PostgreSQL continuous WAL archiving/PITR with encrypted cross-region copies, daily logical dumps, 35-day PITR and monthly restore drills. Version private object storage and replicate it; back up RabbitMQ definitions, not transient messages. Redis is reconstructible cache/session acceleration and is not the durable source of truth.

Restore drill: declare incident and freeze mutations; create an isolated database at the selected timestamp; verify checksums and Alembic revision; reconcile ledger totals, bookings, webhook IDs and object references; deploy the same immutable image; run smoke tests; obtain incident-commander approval; switch traffic; preserve the failed environment for forensics; document actual RPO/RTO.

Disaster procedure: rotate exposed secrets, block provider webhooks if integrity is uncertain, restore databases/storage, replay only signature-verified deduplicated events, reconcile providers, notify affected users under applicable law, and complete a blameless review.
