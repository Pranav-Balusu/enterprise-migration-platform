"""Cross-object integrity checks that single-field validation cannot express."""

from collections import Counter
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.document import IRDocument


def _duplicates(values, label: str) -> list[str]:
    return [f"duplicate {label}: {v}" for v, n in Counter(values).items() if n > 1]


def find_reference_errors(doc: "IRDocument") -> list[str]:
    """Return every broken reference; an empty list means the document is consistent."""
    errors: list[str] = []
    errors += _duplicates((s.system_id for s in doc.systems), "system_id")
    errors += _duplicates((t.table_id for t in doc.tables), "table_id")
    errors += _duplicates((e.expression_id for e in doc.expressions), "expression_id")
    errors += _duplicates((c.conversion_id for c in doc.conversions), "conversion_id")
    errors += _duplicates((m.mapping_id for m in doc.mappings), "mapping_id")
    errors += _duplicates((r.relationship_id for r in doc.relationships), "relationship_id")

    systems = {s.system_id for s in doc.systems}
    for system_id in (doc.source_system_id, doc.target_system_id):
        if system_id not in systems:
            errors.append(f"unknown system: {system_id}")
    if doc.source_system_id == doc.target_system_id:
        errors.append("source and target system must differ")

    tables = {t.table_id: t for t in doc.tables}
    columns = {t.table_id: {c.name for c in t.columns} for t in doc.tables}

    def check(table_id: str, names, where: str) -> None:
        for name in names:
            if name not in columns.get(table_id, set()):
                errors.append(f"{where}: unknown column {table_id}.{name}")

    for table in doc.tables:
        where = f"table {table.table_id}"
        if table.system_id not in systems:
            errors.append(f"{where}: unknown system {table.system_id}")
        errors += _duplicates((c.name for c in table.columns), f"column in {where}")
        check(table.table_id, table.primary_key, where)
        for group in (*table.unique_constraints, *table.indexes):
            check(table.table_id, group.columns, where)
        for key in table.foreign_keys:
            check(table.table_id, key.columns, where)
            check(key.referenced_table_id, key.referenced_columns, where)
            if len(key.columns) != len(key.referenced_columns):
                errors.append(f"{where}: foreign key {key.name} column counts differ")

    for rel in doc.relationships:
        for ref in (rel.from_column, rel.to_column):
            check(ref.table_id, (ref.column,), f"relationship {rel.relationship_id}")

    expressions = {e.expression_id for e in doc.expressions}
    for expression in doc.expressions:
        where = f"expression {expression.expression_id}"
        for ref in expression.inputs:
            check(ref.table_id, (ref.column,), where)
        for dependency in expression.depends_on:
            if dependency not in expressions:
                errors.append(f"{where}: unknown dependency {dependency}")
    try:
        TopologicalSorter({e.expression_id: e.depends_on for e in doc.expressions}).prepare()
    except CycleError:
        errors.append("expression dependencies contain a cycle")

    for conversion in doc.conversions:
        if conversion.expression_id not in expressions:
            errors.append(f"conversion {conversion.conversion_id}: unknown expression")

    for mapping in doc.mappings:
        where = f"mapping {mapping.mapping_id}"
        for ref, system_id, side in (
            (mapping.source, doc.source_system_id, "source"),
            (mapping.target, doc.target_system_id, "target"),
        ):
            check(ref.table_id, (ref.column,), where)
            table = tables.get(ref.table_id)
            if table and table.system_id != system_id:
                errors.append(f"{where}: {side} column belongs to the wrong system")
        if mapping.expression_id and mapping.expression_id not in expressions:
            errors.append(f"{where}: unknown expression")
    return errors
