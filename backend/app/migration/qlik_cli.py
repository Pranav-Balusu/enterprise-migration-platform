"""Convert a load script and measures: python -m backend.app.migration.qlik_cli"""

import argparse
import csv
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ..conversion.dax.converter import to_dax
from ..conversion.dax.parser import Unsupported
from ..conversion.power_query.converter import to_m
from ..database.session import session_factory
from ..extraction.qlik_extractor.script import parse_script
from ..intermediate.models.document import IRDocument, Provenance, SourceArtifact
from ..intermediate.models.logic import (
    Conversion,
    ConversionStatus,
    Expression,
    Language,
    Origin,
)
from ..intermediate.models.schema import Column, ColumnRef, Relationship, Table
from ..intermediate.models.system import Environment, SystemRef, SystemType
from ..repositories.ir_repository import IRRepository
from ..storage.artifact_store import LocalArtifactStore

OUTPUT = Path("var/powerbi")


def _conversion(number, expression_id, language, status, text, warnings, unsupported):
    confidence = {"converted": 0.6 if warnings else 0.9, "partial": 0.5}.get(status, 0.0)
    return Conversion(
        conversion_id=f"conv-{number}",
        expression_id=expression_id,
        target_language=language,
        status=ConversionStatus(status),
        origin=Origin.RULE,
        confidence=confidence,
        target_text=text,
        warnings=tuple(warnings),
        unsupported_constructs=tuple(unsupported),
    )


def build(script_path: Path, measures_path: Path, project: str):
    """Return the IR document, a review report and the generated files."""
    loads = parse_script(script_path.read_text(encoding="utf-8-sig"))
    with measures_path.open(newline="", encoding="utf-8-sig") as handle:
        measures = list(csv.DictReader(handle))

    model = {s.table: [alias for _, alias in s.fields] for s in loads if not s.problem}
    expressions, conversions, report = [], [], ["# QlikView conversion review", ""]
    files: dict[str, str] = {}

    def record(name, language, source, target, status, text, warnings, problems, used):
        number = len(expressions) + 1
        kind = "measure" if language is Language.QLIK_EXPRESSION else "load"
        key = f"{kind}:{name}" if kind == "measure" else f"load:{number}"
        expressions.append(
            Expression(
                expression_id=key,
                language=language,
                source_text=source,
                inputs=tuple(ColumnRef(table_id=t, column=c) for t, c in used),
            )
        )
        conversions.append(_conversion(number, key, target, status, text, warnings, problems))
        report.extend([f"## {name}: {status}", "", "Original:", ""])
        report.extend([*(f"    {line}" for line in source.splitlines()), ""])
        if text:
            report.extend(["Generated:", "", *(f"    {line}" for line in text.splitlines()), ""])
        report.extend([*(f"- {note}" for note in [*warnings, *problems]), ""])

    for index, load in enumerate(loads, start=1):
        query, status, warnings, problems = None, "unsupported", [], []
        try:
            query = to_m(load)
            status = "converted"
            warnings = ["set column data types and use a full file path in Power BI"]
            files[f"table_{index}.pq"] = query
        except Unsupported as problem:
            problems = [str(problem)]
        record(
            load.table or f"statement {index}",
            Language.QLIK_LOAD_SCRIPT,
            load.text,
            Language.POWER_QUERY_M,
            status,
            query,
            warnings,
            problems,
            [],
        )

    dax_lines = []
    for row in measures:
        result = to_dax(row["expression"], model)
        record(
            row["name"],
            Language.QLIK_EXPRESSION,
            row["expression"],
            Language.DAX,
            result.status,
            result.dax,
            result.warnings,
            result.unsupported,
            sorted(set(result.fields)),
        )
        if result.dax:
            dax_lines.append(f"{row['name']} = {result.dax}")
    files["measures.dax"] = "\n".join(dax_lines) + "\n"

    owners: dict[str, list[str]] = {}
    for table, columns in model.items():
        for column in columns:
            owners.setdefault(column, []).append(table)
    relationships = []
    report.extend(["## Associations (confirm direction and cardinality)", ""])
    for column, tables in owners.items():
        for other in tables[1:]:
            relationships.append(
                Relationship(
                    relationship_id=f"rel-{len(relationships) + 1}",
                    from_column=ColumnRef(table_id=tables[0], column=column),
                    to_column=ColumnRef(table_id=other, column=column),
                )
            )
            report.append(f"- {tables[0]}[{column}] with {other}[{column}]")
    files["review.md"] = "\n".join(report) + "\n"

    now = datetime.now(UTC)
    artifacts = tuple(
        SourceArtifact(
            artifact_id=path.name,
            uri=path.as_posix(),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in (script_path, measures_path)
    )
    systems = tuple(
        SystemRef(system_id=i, system_type=t, name=i, environment=Environment.DEVELOPMENT)
        for i, t in (("qlik", SystemType.QLIKVIEW), ("powerbi", SystemType.POWER_BI))
    )
    tables = tuple(
        Table(
            table_id=name,
            system_id="qlik",
            schema_name="",
            name=name,
            columns=tuple(
                Column(name=c, data_type="unknown", nullable=True, ordinal=n)
                for n, c in enumerate(columns, start=1)
            ),
        )
        for name, columns in model.items()
    )
    document = IRDocument(
        ir_id=uuid4(),
        project_id=project,
        created_at=now,
        source_system_id="qlik",
        target_system_id="powerbi",
        systems=systems,
        provenance=Provenance(
            extractor_name="qlik-script",
            extractor_version="1.0",
            extracted_at=now,
            source_artifacts=artifacts,
        ),
        tables=tables,
        relationships=tuple(relationships),
        expressions=tuple(expressions),
        conversions=tuple(conversions),
    )
    return document, files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, required=True)
    parser.add_argument("--measures", type=Path, required=True)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()

    document, files = build(args.script, args.measures, args.project)
    with session_factory().begin() as session:
        IRRepository(session, LocalArtifactStore("var/artifacts")).save(document)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for old in OUTPUT.glob("table_*.pq"):
        old.unlink()
    for name, content in files.items():
        (OUTPUT / name).write_text(content, encoding="utf-8")
    for status in ConversionStatus:
        count = sum(c.status is status for c in document.conversions)
        print(f"{status.value}: {count}")
    print(f"Saved IR {document.ir_id}; review {OUTPUT / 'review.md'}")


if __name__ == "__main__":
    main()
