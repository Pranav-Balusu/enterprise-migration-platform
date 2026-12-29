# Metadata database and artifact storage

`IRRepository` -> `LocalArtifactStore` (bytes) + PostgreSQL (`projects`, `ir_artifacts`).

- Artifacts are named by SHA-256 and never overwritten by the application.
- A revision cannot be replaced; changed content needs a new `document_revision`.
- Schema changes go through Alembic: `alembic upgrade head`.
- Back up the database and the artifact folder together.

## Not yet implemented
Users and roles, jobs and execution history, audit events, S3-compatible storage,
and cleanup of files left behind by rolled-back transactions.
