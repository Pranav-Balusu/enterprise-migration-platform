"""Reconcile loaded data: python -m backend.app.validation.cli --ir-id ID"""

import argparse
import os
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, func, select, text

from ..database.models import IRArtifact
from ..database.session import session_factory
from ..intermediate.models.common import ReviewStatus
from ..repositories.ir_repository import IRRepository
from ..storage.artifact_store import LocalArtifactStore
from .reconciliation import Check, metric_query

REPORT = Path("var/reconciliation.md")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ir-id", required=True)
    ir_id = UUID(parser.parse_args().ir_id)

    with session_factory()() as session:
        latest = session.scalar(
            select(func.max(IRArtifact.revision)).where(IRArtifact.ir_id == ir_id)
        )
        if latest is None:
            raise SystemExit("IR id not found")
        repository = IRRepository(session, LocalArtifactStore("var/artifacts"))
        document = repository.load(ir_id, latest)

    approved = [m for m in document.mappings if m.review_status is ReviewStatus.APPROVED]
    if not approved:
        raise SystemExit("no approved mappings; run generate first")
    types = {(t.table_id, c.name): c.data_type for t in document.tables for c in t.columns}
    checks: list[Check] = []
    engine = create_engine(os.environ["SOURCE_DATABASE_URL"]).execution_options(
        postgresql_readonly=True
    )
    with engine.connect() as connection:
        for mapping in approved:
            kind = types[(mapping.source.table_id, mapping.source.column)]
            results = []
            for ref in (mapping.source, mapping.target):
                names, query = metric_query(ref.table_id, ref.column, kind)
                results.append(connection.execute(text(query)).one())
            checks += [
                Check(mapping.target.table_id, mapping.target.column, metric, a, b)
                for metric, a, b in zip(names, *results, strict=True)
            ]
    engine.dispose()

    failed = [c for c in checks if not c.passed]
    lines = ["# Reconciliation", "", "| Column | Metric | Source | Target | Result |"]
    lines.append("|---|---|---|---|---|")
    lines += [
        f"| {c.table}.{c.column} | {c.metric} | {c.source} | {c.target} | "
        f"{'PASS' if c.passed else 'FAIL'} |"
        for c in checks
    ]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(checks) - len(failed)} passed, {len(failed)} failed; report: {REPORT}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
