"""Mapping workflow: `suggest` writes a CSV to review, `generate` writes the SQL."""

import argparse
import csv
import os
from dataclasses import asdict, fields
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine

from ..conversion.sql.load_sql import build_load_sql
from ..conversion.sql.mapping import Structure, Suggestion, suggest
from ..database.session import session_factory
from ..extraction.erp_extractor.relational import extract_document, extract_tables
from ..intermediate.models.common import ReviewStatus
from ..intermediate.models.document import IRDocument
from ..intermediate.models.logic import Mapping, Origin
from ..intermediate.models.schema import ColumnRef
from ..repositories.ir_repository import IRRepository, RevisionConflictError
from ..storage.artifact_store import LocalArtifactStore

CSV_FILE = Path("var/mapping.csv")
SQL_FILE = Path("var/load.sql")
NAMES = [f.name for f in fields(Suggestion)]


def _structure(document: IRDocument, system_id: str) -> Structure:
    return {
        t.table_id: {c.name: c.data_type for c in t.columns}
        for t in document.tables
        if t.system_id == system_id
    }


def _mapping(number: int, item: Suggestion, status: ReviewStatus) -> Mapping:
    return Mapping(
        mapping_id=f"map-{number}",
        source=ColumnRef(table_id=item.source_table, column=item.source_column),
        target=ColumnRef(table_id=item.target_table, column=item.target_column),
        origin=Origin.RULE,
        confidence=item.confidence,
        review_status=status,
    )


def run_suggest(args: argparse.Namespace, repository: IRRepository) -> None:
    engine = create_engine(os.environ["SOURCE_DATABASE_URL"]).execution_options(
        postgresql_readonly=True
    )
    try:
        base = extract_document(engine, args.source_schema, args.project)
        target_tables, _ = extract_tables(engine, args.target_schema, "odw")
    finally:
        engine.dispose()
    document = IRDocument(**{**dict(base), "tables": base.tables + target_tables})
    items = suggest(_structure(document, "erp"), _structure(document, "odw"))
    mappings = tuple(_mapping(n, i, ReviewStatus.PENDING) for n, i in enumerate(items, 1))
    document = IRDocument(**{**dict(document), "mappings": mappings})
    repository.save(document)

    CSV_FILE.parent.mkdir(exist_ok=True)
    with CSV_FILE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*NAMES, "approved"])
        writer.writeheader()
        writer.writerows({**asdict(i), "approved": "no"} for i in items)
    print(f"IR id: {document.ir_id}")
    print(f"{len(items)} suggestions written to {CSV_FILE}")


def run_generate(args: argparse.Namespace, repository: IRRepository) -> None:
    base = repository.load(UUID(args.ir_id), 1)
    with CSV_FILE.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    items = [
        Suggestion(**{**{n: r[n] for n in NAMES}, "confidence": float(r["confidence"])})
        for r in rows
    ]
    flags = [r["approved"].strip().lower() == "yes" for r in rows]
    dependencies = {
        t.table_id: {k.referenced_table_id for k in t.foreign_keys} for t in base.tables
    }
    sql = build_load_sql(
        [i for i, ok in zip(items, flags, strict=True) if ok],
        _structure(base, "erp"),
        _structure(base, "odw"),
        dependencies,
    )
    mappings = tuple(
        _mapping(n, i, ReviewStatus.APPROVED if ok else ReviewStatus.REJECTED)
        for n, (i, ok) in enumerate(zip(items, flags, strict=True), 1)
    )
    revision = 2
    while True:  # each different review becomes a new immutable revision
        try:
            repository.save(
                IRDocument(
                    **{**dict(base), "document_revision": revision, "mappings": mappings}
                )
            )
            break
        except RevisionConflictError:
            revision += 1
    SQL_FILE.write_text(sql, encoding="utf-8")
    print(f"Saved revision {revision}; SQL written to {SQL_FILE}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    first = commands.add_parser("suggest")
    first.add_argument("--project", required=True)
    first.add_argument("--source-schema", default="public")
    first.add_argument("--target-schema", default="odw")
    first.set_defaults(run=run_suggest)
    second = commands.add_parser("generate")
    second.add_argument("--ir-id", required=True)
    second.set_defaults(run=run_generate)
    args = parser.parse_args()
    with session_factory().begin() as session:
        args.run(args, IRRepository(session, LocalArtifactStore("var/artifacts")))


if __name__ == "__main__":
    main()
