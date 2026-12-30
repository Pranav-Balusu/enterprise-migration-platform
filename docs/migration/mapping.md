# Mapping and load SQL

`suggest` -> review `var/mapping.csv` -> `generate` -> `var/load.sql` (dry run).

- Matching uses names only; every suggestion needs explicit approval.
- Each review is saved as a new IR revision.
- SQL is generated, never executed, by the platform.

## Limitations
PostgreSQL only; source and target in one database; one source table per target table;
no joins, custom transformations, query translation or stored procedures.
