"""Suggest source-to-target column mappings from names (standard library only).

Structures are {table_id: {column_name: type_name}}. A suggestion is a guess
about meaning, so a person must approve each one before SQL is generated.
"""

from dataclasses import dataclass
from difflib import SequenceMatcher

Structure = dict[str, dict[str, str]]


@dataclass(frozen=True)
class Suggestion:
    source_table: str
    source_column: str
    target_table: str
    target_column: str
    confidence: float


def _table_base(table_id: str) -> str:
    name = table_id.split(".")[-1].lower()
    for prefix in ("dim_", "fact_", "stg_"):
        name = name.removeprefix(prefix)
    return name.removesuffix("s")


def _column_score(source: str, target: str, table: str) -> float:
    source, target = source.lower(), target.lower()
    if source == target:
        return 1.0
    if source.removeprefix(f"{table}_") == target.removeprefix(f"{table}_"):
        return 0.85
    if target.startswith(f"{source}_") or source.startswith(f"{target}_"):
        return 0.7
    ratio = SequenceMatcher(None, source, target).ratio()
    return round(ratio * 0.8, 2) if ratio >= 0.8 else 0.0


def suggest(source: Structure, target: Structure) -> list[Suggestion]:
    """Pair each source table with its closest target table, then their columns."""
    results: list[Suggestion] = []
    free_tables = set(target)
    for source_table in sorted(source):
        base = _table_base(source_table)
        scored = sorted(
            (-SequenceMatcher(None, base, _table_base(t)).ratio(), t) for t in free_tables
        )
        if not scored or -scored[0][0] < 0.6:
            continue
        target_table = scored[0][1]
        free_tables.remove(target_table)
        pairs = sorted(
            (-_column_score(s, t, base), s, t)
            for s in source[source_table]
            for t in target[target_table]
        )
        used_source: set[str] = set()
        used_target: set[str] = set()
        for negative, s, t in pairs:
            if negative < 0 and s not in used_source and t not in used_target:
                used_source.add(s)
                used_target.add(t)
                results.append(Suggestion(source_table, s, target_table, t, -negative))
    return results
