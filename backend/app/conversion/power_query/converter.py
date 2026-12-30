"""Generate Power Query M for a parsed CSV LOAD statement."""

from ...extraction.qlik_extractor.script import LoadStatement
from ..dax.parser import Unsupported, parse


def _text(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _condition(node) -> str:
    if node[0] == "group":
        return f"({_condition(node[1])})"
    if node[0] == "binary":
        _, operator, left, right = node
        if operator in ("and", "or"):
            return f"{_condition(left)} {operator} {_condition(right)}"
        if operator in ("=", "<>", "<", ">", "<=", ">=") and left[0] == "field":
            value = f"Record.Field(_, {_text(left[1])})"
            if right[0] == "string":
                return f"{value} {operator} {_text(right[1])}"
            if right[0] == "number":
                return f"Number.From({value}) {operator} {right[1]}"
    raise Unsupported("WHERE clause is more than simple field comparisons")


_M_TYPES = {"text": "type text", "integer": "Int64.Type", "decimal": "type number",
            "date": "type date"}


def to_m(load: LoadStatement, types: dict[str, str] | None = None, folder: str = "") -> str:
    """Raise Unsupported rather than emit a query that silently drops a filter."""
    if load.problem:
        raise Unsupported(load.problem)
    path = load.path
    if folder:
        path = folder.rstrip("\\/") + "\\" + path.replace("\\", "/").split("/")[-1]
    steps = [
        f'Source = Csv.Document(File.Contents({_text(path)}), '
        '[Delimiter=",", Encoding=65001])',
        "Headers = Table.PromoteHeaders(Source)",
    ]
    last = "Headers"
    if load.where:
        steps.append(f"Filtered = Table.SelectRows({last}, each {_condition(parse(load.where))})")
        last = "Filtered"
    selected = ", ".join(_text(source) for source, _ in load.fields)
    steps.append(f"Selected = Table.SelectColumns({last}, {{{selected}}})")
    last = "Selected"
    renames = ", ".join(f"{{{_text(a)}, {_text(b)}}}" for a, b in load.fields if a != b)
    if renames:
        steps.append(f"Renamed = Table.RenameColumns({last}, {{{renames}}})")
        last = "Renamed"
    if types:
        pairs = ", ".join(f"{{{_text(c)}, {_M_TYPES[t]}}}" for c, t in types.items())
        steps.append(f'Typed = Table.TransformColumnTypes({last}, {{{pairs}}}, "en-US")')
        last = "Typed"
    return "let\n    " + ",\n    ".join(steps) + f"\nin\n    {last}\n"
