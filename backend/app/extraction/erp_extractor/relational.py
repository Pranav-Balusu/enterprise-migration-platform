"""Read structural metadata from a relational database into IR objects.

SQLAlchemy's inspector hides catalog differences, so only metadata is read,
never table rows.
"""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from ...intermediate.models.document import IRDocument, Provenance
from ...intermediate.models.logic import Severity, ValidationResult
from ...intermediate.models.schema import Column, ColumnSet, ForeignKey, Index, Table, TableKind
from ...intermediate.models.system import Environment, SystemRef, SystemType


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) else None


def _type_name(column_type, engine: Engine) -> str:
    try:
        return column_type.compile(dialect=engine.dialect)
    except Exception:  # unknown or custom types cannot always be rendered
        return type(column_type).__name__


def _comment(inspector, name: str, schema: str) -> str | None:
    try:
        return inspector.get_table_comment(name, schema=schema).get("text")
    except NotImplementedError:
        return None


def extract_tables(
    engine: Engine, schema: str, system_id: str
) -> tuple[tuple[Table, ...], list[tuple[str, str]]]:
    """Return the tables of one schema, plus (table_id, message) warnings."""
    inspector = inspect(engine)
    kinds = {name: TableKind.TABLE for name in inspector.get_table_names(schema=schema)}
    kinds |= {name: TableKind.VIEW for name in inspector.get_view_names(schema=schema)}
    warnings: list[tuple[str, str]] = []
    tables = []

    for name in sorted(kinds):
        table_id = f"{schema}.{name}"
        columns = tuple(
            Column(
                name=c["name"],
                data_type=_type_name(c["type"], engine),
                nullable=bool(c["nullable"]),
                ordinal=position,
                length=_integer(getattr(c["type"], "length", None)),
                precision=_integer(getattr(c["type"], "precision", None)),
                scale=_integer(getattr(c["type"], "scale", None)),
                description=c.get("comment"),
            )
            for position, c in enumerate(inspector.get_columns(name, schema=schema), start=1)
        )
        primary_key: tuple[str, ...] = ()
        foreign_keys, uniques, indexes = [], [], []
        if kinds[name] is TableKind.TABLE:
            primary_key = tuple(
                inspector.get_pk_constraint(name, schema=schema)["constrained_columns"]
            )
            for key in inspector.get_foreign_keys(name, schema=schema):
                target_schema = key["referred_schema"] or inspector.default_schema_name
                target = f"{target_schema}.{key['referred_table']}"
                label = key["name"] or f"fk_{name}_{key['referred_table']}"
                if target_schema != schema:
                    warnings.append((table_id, f"skipped {label}: {target} is outside {schema}"))
                    continue
                foreign_keys.append(
                    ForeignKey(
                        name=label,
                        columns=tuple(key["constrained_columns"]),
                        referenced_table_id=target,
                        referenced_columns=tuple(key["referred_columns"]),
                    )
                )
            for item in inspector.get_unique_constraints(name, schema=schema):
                uniques.append(
                    ColumnSet(
                        name=item["name"] or f"uq_{name}_{len(uniques) + 1}",
                        columns=tuple(item["column_names"]),
                    )
                )
            for item in inspector.get_indexes(name, schema=schema):
                if None in item["column_names"]:
                    warnings.append((table_id, f"skipped expression index {item['name']}"))
                    continue
                indexes.append(
                    Index(
                        name=item["name"],
                        columns=tuple(item["column_names"]),
                        unique=bool(item["unique"]),
                    )
                )
        tables.append(
            Table(
                table_id=table_id,
                system_id=system_id,
                schema_name=schema,
                name=name,
                kind=kinds[name],
                columns=columns,
                primary_key=primary_key,
                foreign_keys=tuple(foreign_keys),
                unique_constraints=tuple(uniques),
                indexes=tuple(indexes),
                description=_comment(inspector, name, schema),
            )
        )
    return tuple(tables), warnings


def extract_document(engine: Engine, schema: str, project_id: str) -> IRDocument:
    """Build an IR document for a PostgreSQL source and a not-yet-mapped ODW target."""
    now = datetime.now(UTC)
    tables, warnings = extract_tables(engine, schema, "erp")
    if not tables:
        raise ValueError(f"no tables or views found in schema {schema!r}")
    source = SystemRef(
        system_id="erp",
        system_type=SystemType.POSTGRESQL,
        name="Source ERP",
        environment=Environment.DEVELOPMENT,
        connection_ref="env:SOURCE_DATABASE_URL",
    )
    target = SystemRef(
        system_id="odw",
        system_type=SystemType.POSTGRESQL,
        name="Target ODW",
        environment=Environment.DEVELOPMENT,
    )
    return IRDocument(
        ir_id=uuid4(),
        project_id=project_id,
        created_at=now,
        source_system_id="erp",
        target_system_id="odw",
        systems=(source, target),
        provenance=Provenance(
            extractor_name="relational", extractor_version="1.0", extracted_at=now
        ),
        tables=tables,
        validation_results=tuple(
            ValidationResult(
                result_id=f"extract-{number}",
                category="extraction",
                passed=False,
                severity=Severity.WARNING,
                message=message,
                checked_at=now,
                subject_id=table_id,
            )
            for number, (table_id, message) in enumerate(warnings, start=1)
        ),
    )
