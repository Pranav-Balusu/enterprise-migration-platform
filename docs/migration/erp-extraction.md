# ERP metadata extraction

Source database -> inspector -> IR document -> artifact store and metadata database.

- Reads structure only (tables, views, columns, keys, indexes, comments), never rows.
- One schema per run. Foreign keys into other schemas are skipped and reported.
- Run: `python -m backend.app.extraction.cli --project demo --schema public`
- Needs `SOURCE_DATABASE_URL` (source) and `DATABASE_URL` (platform metadata).
- Use a read-only account on real sources.

## Not yet supported
SQL Server, check constraints, triggers, stored procedures and view definitions.
