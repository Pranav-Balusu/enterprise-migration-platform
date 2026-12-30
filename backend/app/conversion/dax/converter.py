"""Convert parsed QlikView measures to DAX.

A result is syntactic evidence only: totals and filter context must still be
compared against QlikView.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from .parser import Unsupported, parse

_AGGREGATES = {"sum": "SUM", "avg": "AVERAGE", "min": "MIN", "max": "MAX", "count": "COUNTA"}
_SCALARS = {"len": "LEN", "upper": "UPPER", "lower": "LOWER", "abs": "ABS", "year": "YEAR"}
_ITERATORS = {"sum": "SUMX", "avg": "AVERAGEX", "min": "MINX", "max": "MAXX"}


@dataclass
class DaxResult:
    status: str  # converted | partial | unsupported
    dax: str | None = None
    warnings: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    fields: list[tuple[str, str]] = field(default_factory=list)  # (table, column)


def _table(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _text(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


class _Writer:
    def __init__(self, model: dict[str, list[str]]):
        self.model = model
        self.warnings: list[str] = []
        self.used: list[tuple[str, str]] = []
        self.partial = False

    def column(self, name: str) -> str:
        owners = [t for t, columns in self.model.items() if name in columns]
        if len(owners) != 1:
            problem = "unknown" if not owners else "ambiguous (in several tables)"
            raise Unsupported(f"field {name!r} is {problem}")
        self.used.append((owners[0], name))
        return f"{_table(owners[0])}[{name.replace(']', ']]')}]"

    def write(self, node, row: bool) -> str:
        """``row`` is True inside an aggregation, where bare fields are allowed."""
        kind = node[0]
        if kind == "number":
            return node[1]
        if kind == "string":
            return _text(node[1])
        if kind == "field":
            if not row:
                raise Unsupported(f"field {node[1]!r} outside an aggregation")
            return self.column(node[1])
        if kind == "group":
            return f"({self.write(node[1], row)})"
        if kind == "unary":
            inner = self.write(node[2], row)
            return f"NOT({inner})" if node[1] == "not" else f"-{inner}"
        if kind == "binary":
            _, operator, left, right = node
            if operator in ("=", "<>") and "string" in (left[0], right[0]):
                self.warnings.append("DAX text comparison ignores case; QlikView does not")
            a, b = self.write(left, row), self.write(right, row)
            if operator == "/":
                return f"DIVIDE({a}, {b})"
            operator = {"and": "&&", "or": "||"}.get(operator, operator)
            return f"{a} {operator} {b}"
        return self.call(node, row)

    def call(self, node, row: bool) -> str:
        _, name, arguments, distinct, filters = node
        if (distinct and name != "count") or (filters and name not in _AGGREGATES):
            raise Unsupported(f"modifier on {name}()")
        if name in _AGGREGATES:
            if row or len(arguments) != 1:
                raise Unsupported(f"nested or multi-argument {name}()")
            result = self.aggregate(name, arguments[0], distinct)
            return self.filtered(result, filters) if filters else result
        if name == "if" and len(arguments) in (2, 3):
            return f"IF({', '.join(self.write(a, row) for a in arguments)})"
        if name in _SCALARS and len(arguments) == 1:
            return f"{_SCALARS[name]}({self.write(arguments[0], row)})"
        if name == "round" and len(arguments) == 2 and arguments[1][0] == "number":
            step = Decimal(arguments[1][1]).normalize()
            if step > 0 and step.as_tuple().digits == (1,):
                return f"ROUND({self.write(arguments[0], row)}, {-step.as_tuple().exponent})"
        raise Unsupported(f"function {name}() with these arguments")

    def aggregate(self, name: str, argument, distinct: bool) -> str:
        if argument[0] == "field":
            function = "DISTINCTCOUNTNOBLANK" if distinct else _AGGREGATES[name]
            return f"{function}({self.column(argument[1])})"
        if distinct or name not in _ITERATORS:
            raise Unsupported(f"{name}() over an expression")
        before = len(self.used)
        body = self.write(argument, True)
        tables = {t for t, _ in self.used[before:]}
        if len(tables) != 1:
            raise Unsupported("aggregation over fields from several (or no) tables")
        return f"{_ITERATORS[name]}({_table(tables.pop())}, {body})"

    def filtered(self, aggregate: str, filters) -> str:
        parts = []
        for name, values in filters:
            column = self.column(name)
            literals = [_text(v) if kind == "string" else v for kind, v in values]
            parts.append(f"{column} IN {{{', '.join(literals)}}}")
        self.partial = True
        self.warnings.append("set analysis became CALCULATE; verify selection behaviour")
        return f"CALCULATE({aggregate}, {', '.join(parts)})"


def to_dax(expression: str, model: dict[str, list[str]]) -> DaxResult:
    writer = _Writer(model)
    try:
        dax = writer.write(parse(expression.strip().removeprefix("=")), False)
    except Unsupported as problem:
        return DaxResult("unsupported", unsupported=[str(problem)])
    status = "partial" if writer.partial else "converted"
    return DaxResult(status, dax, sorted(set(writer.warnings)), fields=writer.used)
