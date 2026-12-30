"""Compare column statistics between source and target (no row data is read out)."""

from dataclasses import dataclass

_NUMERIC = ("SMALLINT", "INTEGER", "BIGINT", "NUMERIC", "DECIMAL", "REAL", "DOUBLE")


@dataclass(frozen=True)
class Check:
    table: str
    column: str
    metric: str
    source: object
    target: object

    @property
    def passed(self) -> bool:
        return self.source == self.target


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def metric_query(table_id: str, column: str, data_type: str) -> tuple[list[str], str]:
    """Return metric names and one SELECT that computes them in that order."""
    name = _quote(column)
    metrics = {
        "rows": "COUNT(*)",
        "nulls": f"COUNT(*) - COUNT({name})",
        "distinct": f"COUNT(DISTINCT {name})",
    }
    if data_type.upper().startswith(_NUMERIC):
        metrics["sum"] = f"SUM({name})"
    table = ".".join(_quote(p) for p in table_id.split(".", 1))
    return list(metrics), f"SELECT {', '.join(metrics.values())} FROM {table}"
