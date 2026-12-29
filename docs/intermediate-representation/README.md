# Intermediate Representation 1.0

Flow: extractor -> `IRDocument` -> `serialize` -> artifact -> `deserialize` -> converter/validator.

## Decisions
- **Envelope:** the SHA-256 digest is stored beside the content it covers.
- **No status in the document:** artifacts are immutable; job status belongs in the database.
- **Original and converted logic are separate:** `Expression` and `Conversion`.
- **Versions:** `schema_version` is the format; `document_revision` is this document's history.
- **Lineage:** derived from `Mapping`, `Expression.inputs` and `depends_on`, not stored twice.
- **Secrets:** only `env:`, `vault:` or `secret:` references are accepted in `connection_ref`.

## Changing the schema
Bump `CURRENT_VERSION`, update the `schema_version` literal, add a step to `MIGRATIONS`,
and keep a saved artifact of the old version as a compatibility test.

## Limitations
- The digest is not a digital signature.
- Free-text fields (expressions, descriptions) are not scanned for secrets.
- Persistence, immutable storage and execution history are not implemented yet.
