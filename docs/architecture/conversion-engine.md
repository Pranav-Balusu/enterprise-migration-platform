# Conversion engine

query -> CTE units -> mapping gate -> approved answer -> cache -> model -> verify ->
one repair -> engineer approval -> reuse

| Principle | Where |
|---|---|
| Rules before models | Units without ERP tables are copied; unclear mappings ask first |
| Context pruning (retrieval by table name) | `_context` sends only related columns and code |
| Decomposition | One model request per CTE |
| Caching and reuse | Keys include SQL, knowledge, prompt version and model |
| Guardrails | Name, bind variable and SELECT-only checks; output is never executed |
| Bounded cost | One repair, a call limit and a size limit |
| Human in the loop | Model output is never marked high confidence |
| Provider abstraction | `llm.py`: Ollama or manual (Copilot Chat) |
| Observability | `metrics.jsonl`: status, calls, tokens, seconds |

## Not built
Copilot SDK adapter, column-level lineage from ODW load code, result comparison on Oracle,
semantic search, job queue, user accounts, roles, audit log, rate limits and deployment.
Output column names are not checked. Very large definitions make a unit too large.

## Rules, lineage and comparison
- `column_mappings.csv` lets fully covered query parts convert with no model call.
- `tools learn` suggests those mappings from `INSERT ... SELECT` load code (not MERGE).
- `tools compare` writes Oracle SQL comparing row counts and differences.
  Both queries must be runnable from one connection.
