"""Build PostgreSQL INSERT ... SELECT statements from approved mappings.

Assumes source and target are schemas in the same database.
"""

from graphlib import TopologicalSorter

from .mapping import Structure, Suggestion


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table(table_id: str) -> str:
    return ".".join(_quote(part) for part in table_id.split(".", 1))


def build_load_sql(
    approved: list[Suggestion],
    source: Structure,
    target: Structure,
    dependencies: dict[str, set[str]],
) -> str:
    """Return a dry-run script (it ends in ROLLBACK). Referenced tables load first."""
    by_target: dict[str, list[Suggestion]] = {}
    for item in approved:
        # Only names that really exist may reach the SQL text.
        if item.source_column not in source.get(item.source_table, {}):
            raise ValueError(f"unknown source column in mapping: {item.source_column}")
        if item.target_column not in target.get(item.target_table, {}):
            raise ValueError(f"unknown target column in mapping: {item.target_column}")
        by_target.setdefault(item.target_table, []).append(item)
    if not by_target:
        raise ValueError("no approved mappings")

    order = TopologicalSorter(
        {t: dependencies.get(t, set()) - {t} for t in sorted(by_target)}
    ).static_order()
    statements = []
    for table in order:
        if table not in by_target:
            continue
        items = by_target[table]
        if len({i.source_table for i in items}) > 1:
            raise ValueError(f"{table} has several source tables; joins are not supported")
        if len({i.target_column for i in items}) != len(items):
            raise ValueError(f"{table} has a target column mapped twice")
        notes, selected = [], []
        for item in items:
            have = source[item.source_table][item.source_column]
            want = target[table][item.target_column]
            column = _quote(item.source_column)
            if have != want:
                notes.append(f"-- REVIEW {item.target_column}: {have} converted to {want}")
                column = f"CAST({column} AS {want})"
            selected.append(column)
        for name in sorted(set(target[table]) - {i.target_column for i in items}):
            notes.append(f"-- REVIEW {name}: no source column mapped")
        columns = ", ".join(_quote(i.target_column) for i in items)
        statements.append(
            "\n".join(
                notes
                + [
                    f"INSERT INTO {_table(table)} ({columns})",
                    f"SELECT {', '.join(selected)}",
                    f"FROM {_table(items[0].source_table)};",
                ]
            )
        )
    header = "-- Dry run: nothing is kept. Change ROLLBACK to COMMIT only after review."
    return "\n\n".join([header, "BEGIN;", *statements, "ROLLBACK;"]) + "\n"
