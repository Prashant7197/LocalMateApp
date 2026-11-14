# Safety and support privacy and retention

Safety cases can contain highly sensitive allegations, contact details, location context, and evidence. Access follows least privilege: users can submit evidence only to cases they opened; support/admin roles alone can use the safety dashboard, internal notes, escalation controls, and signed evidence-download URLs. Every sensitive access is audited.

Trusted-contact destinations are returned masked and are never exposed through public APIs. Evidence is stored in private object storage and accessed through short-lived signed URLs. Allowed types are JPEG, PNG, PDF, MP4, and MPEG audio; size is capped by `MAX_SAFETY_EVIDENCE_BYTES`.

Evidence defaults to `SAFETY_EVIDENCE_RETENTION_DAYS` (365 days). Closed/resolved case content defaults to `SAFETY_CASE_RETENTION_DAYS` (2555 days) for legal and safety audit needs. Scheduled maintenance deletes expired objects, removes internal notes, and replaces narrative/location fields with a retention marker while preserving non-content audit metadata. Production policy must shorten or extend these periods where applicable law, litigation hold, or regulator direction requires it.
